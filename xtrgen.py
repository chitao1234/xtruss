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
            elif elem.tag == "struct":
                return Struct(self, elem)
            elif elem.tag == "union":
                return Union(self, elem)
            elif elem.tag == "request":
                return Request(self, elem)
            elif elem.tag == "xidtype":
                return XIDType(elem)
            elif elem.tag == "xidunion":
                return XIDUnion(self, elem)
            elif elem.tag == "enum":
                return Enum(self, elem)
            elif elem.tag == "typedef":
                return TypeDef(self, elem)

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

    def parse_expression(self, elem, context=None):
        if elem.tag == "fieldref":
            return FieldRef(elem, context)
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
        }

class Type(object):
    def __init__(self, elem):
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
    def __init__(self, header, elem):
        super(Struct, self).__init__(elem)
        self.contents = [ ]
        for subelem in elem:
            if subelem.tag == "pad":
                self.contents.append(Pad(subelem))
            elif subelem.tag == "field":
                self.contents.append(Field(header, subelem))
            elif subelem.tag == "fd":
                self.contents.append(FD(header, subelem))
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

class Union(Struct):
    pass

class Request(Struct):
    def __init__(self, header, elem):
        super(Request, self).__init__(header, elem)
        self.opcode = int(elem.attrib["opcode"])
        self.reply = None
        replyelem = elem.find("./reply")
        self.displayname = header.extension_name + self.name
        self.header = header
        self.reply = None
        if replyelem != None:
            self.reply = Reply(header, replyelem, self)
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
    def __init__(self, header, elem, request):
        super(Reply, self).__init__(header, elem)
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

class Pad(object):
    def __init__(self, elem):
        self.align = int(elem.attrib.get("align", 1))
        self.bytes = int(elem.attrib.get("bytes", 0))
    def xtruss_fieldparser(self, offset):
        return ""
    def size(self):
        return self.bytes

class Field(object):
    def __init__(self, header, elem):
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
    def __init__(self, header, elem):
        self.name = elem.attrib["name"]

class XIDType(ScalarType):
    def __init__(self, elem):
        super(XIDType, self).__init__(elem)
        self.xtruss_format = self.name
    size = 4

class XIDUnion(XIDType):
    def __init__(self, header, elem):
        super(XIDUnion, self).__init__(elem)
        self.members = [ ]
        for subelem in elem:
            if subelem.tag == "type":
                self.members.append(header.get_type(subelem.text))

class Enum(Type):
    def __init__(self, header, elem):
        super(Enum, self).__init__(elem)
        self.values = { }
        for item in elem:
            if item.tag == "item":
                self.values[item.attrib["name"]] = (
                    header.parse_expression(item[0]))
    def xtruss_enum(self):
        return "".join([", %s, %s" % (c_str(n), v)
                          for n, v in self.values.items()])

# This is called (and named) as though it were a constructor.
def TypeDef(header, elem):
    t = copy(header.get_type(elem.attrib["oldname"]))
    t.name = elem.attrib["newname"]
    return t

class Expression(object):
    pass

class FieldRef(Expression):
    def __init__(self, elem, context):
        self.target = context.get_field(elem.text)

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
