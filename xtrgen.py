#! /usr/bin/python

import argparse
from copy import copy
from errno import ENOENT
from os import path
import sys

import xml.etree.ElementTree as ET

def c_str(s):
    # FIXME
    return '"%s"' % s

class XMLObjectifier(object):
    @classmethod
    def objectify(cls, elem, *args):
        return cls.tagmap[elem.tag](elem, *args)

class FormatError(Exception):
    pass

class TypeNotFoundError(LookupError):
    pass

class HeaderNotFoundError(Exception):
    pass

class Header(object):
    def __init__(self, file):
        root = ET.parse(file).getroot()
        if root.tag != "xcb":
            raise FormatError, "Not an xcb/proto file"
        self.header_name = root.attrib["header"]
        self.headers = { self.header_name: self,
                         "__primitive_types__": PrimitiveTypes() }
        self.extension_name = ""
        if "extension-name" in root.attrib:
            self.extension_name = root.attrib["extension-name"]
            self.c_tag = "EXT_" + self.extension_name.upper()
        self.import_header("xproto")
        self.types = { }
        retryqueue = { }
        def load_with_retry(elem):
            try:
                t = self.load_elem(elem)
                if t == None: return
                self.add_type(t)
            except TypeNotFoundError as e:
                missingtype = e.args[0]
                retryqueue.setdefault(missingtype, []).append(elem)
                return
            for elem in retryqueue.get(t.name, []):
                load_with_retry(elem)
            try: del retryqueue[t.name]
            except KeyError: pass
        for elem in root:
            load_with_retry(elem)
        for typename in retryqueue.keys():
            raise TypeNotFoundError(typename)

    def load_elem(self, elem):
        if elem.tag == "import":
            self.import_header(elem.text)
            return None
        else:
            return TypeObjectifier.objectify(elem, self)

    def import_header(self, other_header):
        if other_header in self.headers: return
        for dir in cfg.include_dir:
            try:
                fn = path.join(dir, other_header + ".xml")
                self.headers[other_header] = Header(fn)
                return
            except IOError as e:
                if e.errno != ENOENT: raise
        raise HeaderNotFoundError, ("Header '%s' not found on include path" %
                                    other_header)
    def add_type(self, newtype):
        self.types[newtype.name] = newtype
    def get_type(self, wanttype):
        if ":" in wanttype:
            headername, typename = wanttype.split(":")
            return self.headers[headername].types[typename]
        gottypes = [ ]
        for header in self.headers.values():
            if wanttype in header.types:
                gottypes.append(header.types[wanttype])
        if len(gottypes) == 0:
            raise TypeNotFoundError, wanttype
        if len(gottypes) > 1:
            raise FormatError, "Type '%s' is ambiguous" % wanttype
        return gottypes[0]

    @classmethod
    def parse_expression(self, elem, container=None):
        if elem.tag == "op":
            return Op(elem, container)
        elif elem.tag == "fieldref":
            return FieldRef(elem, container)
        elif elem.tag == "value":
            return int(elem.text)
        elif elem.tag == "bit":
            1 << int(elem.text)
        else:
            raise Exception, "Unsupported expression type %s" % ET.tostring(elem)

    def xtruss_requestparser(self):
        requests = [r for r in self.types.values() if isinstance(r, Request)]
        requests.sort(key=lambda x: x.opcode)
        return "\n".join([r.xtruss_requestparser() for r in requests])
    def xtruss_replyparser(self):
        requests = [r for r in self.types.values()
                    if isinstance(r, Request) and r.reply]
        requests.sort(key=lambda x: x.opcode)
        return "\n".join([r.reply.xtruss_replyparser() for r in requests])

class PrimitiveTypes(Header):
    def __init__(self):
        self.header_name = "__primitive_types__"
        self.headers = { self.header_name: self }
        self.types = {
            "BOOL": PrimitiveType("BOOL", xtruss_format="BOOLEAN", size=1),
            "BYTE": PrimitiveType("BYTE", xtruss_format="HEX8", size=1),
            "CARD8": PrimitiveType("CARD8", xtruss_format="DECU", size=1),
            "CARD16": PrimitiveType("CARD16", xtruss_format="DECU", size=2),
            "CARD32": PrimitiveType("CARD32", xtruss_format="DECU", size=4),
            "INT8": PrimitiveType("INT8", xtruss_format="DEC8", size=1),
            "INT16": PrimitiveType("INT16", xtruss_format="DEC16", size=2),
            "INT32": PrimitiveType("INT32", xtruss_format="DEC32", size=4),
            "char": PrimitiveType("char", xtruss_format="HEX8", size=1),
            "void": PrimitiveType("void", xtruss_format="HEX8", size=1),
        }

class Type(object):
    def __init__(self, elem, header):
        self.setname(elem)
    def setname(self, elem):
        self.name = elem.attrib["name"]

class ScalarType(Type):
    def xtruss_fieldparser(self, field, offset):
        format = self.xtruss_format
        if field.enum != None:
            format = "ENUM"
        enum = field.enum or field.altenum
        if enum: format += " | SPECVAL"
        return "  xlog_param(xl, %s, %s, FETCH%d(data, %s)%s);\n" % (
            c_str(field.name), format, self.size * 8, str(offset),
            enum.xtruss_enum() if enum else "")

class PrimitiveType(ScalarType):
    def __init__(self, name, xtruss_format=None, size=0):
        self.name = name
        self.xtruss_format = xtruss_format
        self.size = size

class Struct(Type):
    def __init__(self, elem, header):
        super(Struct, self).__init__(elem, header)
        self.contents = [ ]
        self.fieldnames = { }
        for subelem in elem:
            member = StructObjectifier.objectify(subelem, header, self)
            if member == None:
                continue
            self.contents.append(member)
            if hasattr(member, 'name'):
                self.fieldnames[member.name] = member
        self.size = sum([x.size() for x in self.contents])
    def xtruss_structparser(self, offset = 0):
        ret = ""
        for c in self.contents:
            ret += c.xtruss_fieldparser(offset)
            offset += c.size()
        return ret
    def xtruss_fieldparser(self, field, offset=0):
        return ("  /* STRUCT %s@%d */\n" % (self.name, offset) +
                "  xlog_param(xl, %s, SETBEGIN);\n" % (c_str(field.name),)+
                self.xtruss_structparser(offset) +
                "  xlog_set_end(xl)\n")
    def offsetof(self, field):
        return sum([x.size() 
                    for x in self.contents[:self.contents.index(field)]])
    def get_field(self, fieldname):
        return self.fieldnames[fieldname]

class Union(Struct):
    pass

class XIDType(ScalarType):
    def __init__(self, elem, header):
        super(XIDType, self).__init__(elem, header)
        self.xtruss_format = self.name
    size = 4

class XIDUnion(XIDType):
    def __init__(self, elem, header):
        super(XIDUnion, self).__init__(elem, header)
        self.members = [ ]
        for subelem in elem:
            if subelem.tag == "type":
                self.members.append(header.get_type(subelem.text))

class Enum(Type):
    def __init__(self, elem, header):
        super(Enum, self).__init__(elem, header)
        self.values = { }
        for item in elem:
            if item.tag == "item":
                self.values[item.attrib["name"]] = (
                    header.parse_expression(item[0]))
    def xtruss_enum(self):
        return "".join([", %s, %s" % (c_str(n), v)
                          for n, v in self.values.items()])

# This is called (and named) as though it were a constructor.
def TypeDef(elem, header):
    t = copy(header.get_type(elem.attrib["oldname"]))
    t.name = elem.attrib["newname"]
    return t

class Request(Struct):
    def __init__(self, elem, header):
        super(Request, self).__init__(elem, header)
        self.opcode = int(elem.attrib["opcode"])
        self.reply = None
        replyelem = elem.find("./reply")
        self.displayname = header.extension_name + self.name
        self.header = header
        self.reply = None
        if replyelem != None:
            self.reply = Reply(replyelem, header, self)
    def xtruss_requestparser(self):
        ret = ("case %s | %s:\n" %
               (self.header.c_tag, str(self.opcode)))
        ret += ("  xlog_request_name(xl, req, %s, TRUE)\n" %
                c_str(self.displayname))
        ret += self.xtruss_structparser(offset=4)
        if self.reply:
            ret += "  req->replies = 1;\n"
        ret += "  break;\n"
        return ret

class Reply(Struct):
    def __init__(self, elem, header, request):
        super(Reply, self).__init__(elem, header)
        self.request = request
        self.header = header
    def setname(self, elem):
        pass
    def xtruss_replyparser(self):
        ret = ("case %s | %s:\n" %
               (self.header.c_tag, str(self.request.opcode)))
        ret += ("  /* %s */\n" % self.request.displayname)
        class ReplyOffset(int):
            def __add__(self, other):
                return 8 - 1 + other
        ret += self.xtruss_structparser(ReplyOffset(1))
        ret += "  break;\n"
        return ret

def Event(elem, header):
    return None

def Error(elem, header):
    return None

def EventCopy(elem, header):
    return None

def ErrorCopy(elem, header):
    return None

class TypeObjectifier(XMLObjectifier):
    tagmap = {
        "struct": Struct,
        "union": Union,
        "xidtype": XIDType,
        "xidunion": XIDUnion,
        "enum": Enum,
        "typedef": TypeDef,
        "request": Request,
        "event": Event,
        "error": Error,
        "eventcopy": EventCopy,
        "errorcopy": ErrorCopy,
    }

class Pad(object):
    def __init__(self, elem, header, container):
        self.align = int(elem.attrib.get("align", 1))
        self.bytes = int(elem.attrib.get("bytes", 0))
    def xtruss_fieldparser(self, offset):
        return ""
    def size(self):
        return self.bytes

class Field(object):
    def __init__(self, elem, header, container):
        self.name = elem.attrib["name"]
        self.enum = None
        self.altenum = None
        self.mask = None
        self.altmask = None
        self.type = header.get_type(elem.attrib["type"])
        if "enum" in elem.attrib:
            self.enum = header.get_type(elem.attrib["enum"])
        if "altenum" in elem.attrib:
            self.altenum = header.get_type(elem.attrib["altenum"])
        if "mask" in elem.attrib:
            self.mask = header.get_type(elem.attrib["mask"])
        if "altmask" in elem.attrib:
            self.altmask = header.get_type(elem.attrib["altmask"])
    def xtruss_fieldparser(self, offset):
        return self.type.xtruss_fieldparser(self, offset)
    def size(self):
        return self.type.size

class FD(object):
    def __init__(self, elem, header, container):
        self.name = elem.attrib["name"]

class List(object):
    def __init__(self, elem, header, container):
        self.name = elem.attrib["name"]
        self.type = header.get_type(elem.attrib["type"])
        if len(elem):
            self.nmembers = header.parse_expression(elem[0], container)
        else:
            self.nmembers = LengthRef(container) # FIXME
    def xtruss_fieldparser(self, offset):
        return "  /* LIST of %s %s @ %s */\n" % (self.nmembers, self.type, offset)
    def size(self):
        return self.nmembers * self.type.size

class ValueParam(object):
    def __init__(self, elem, header, container):
        pass
    def size(self):
        # FIXME
        return 0

class StructObjectifier(XMLObjectifier):
    tagmap = {
        "pad": Pad,
        "field": Field,
        "fd": FD,
        "list": List,
        "exprfield": Field,
        "valueparam": ValueParam,
        "doc": lambda *x: None,
        "reply": lambda *x: None,
    }

class Expression(object):
    def __add__(self, other):
        return Op("+", self, other)
    def __radd__(self, other):
        return Op("+", other, self)
    def __mul__(self, other):
        return Op("*", self, other)

class Op(Expression):
    def __init__(self, *args):
        if len(args) == 3:
            self.op, self.left, self.right = args
        else:
            elem, container = args
            self.op = elem.attrib["op"]
            self.left = Header.parse_expression(elem[0], container)
            self.right = Header.parse_expression(elem[1], container)
    def __str__(self):
        return "(%s %s %s)" % (self.left, self.op, self.right)

class FieldRef(Expression):
    def __new__(cls, elem, container):
        # There's something magic about the name "length"
        if elem.text == "length":
            return LengthRef(container)
        return super(FieldRef, cls).__new__(cls, elem, container)
    def __init__(self, elem, container):
        self.target = container.get_field(elem.text)

class LengthRef(Expression):
    def __init__(self, container):
        pass

def main():
    parser = argparse.ArgumentParser(description="xtruss code generator")
    parser.add_argument("source")
    parser.add_argument("-I", dest="include_dir", action='append', default=[])

    global cfg
    cfg = parser.parse_args()
    cfg.include_dir = [path.dirname(cfg.source)] + cfg.include_dir

    print "/* REQUESTS */"
    print Header(cfg.source).xtruss_requestparser()
    print "/* REPLIES */"
    print Header(cfg.source).xtruss_replyparser()

try:
    main()
#except Exception as e:
#    exit(e)
except KeyboardInterrupt:
    exit(129)
