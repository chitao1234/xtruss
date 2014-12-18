#! /usr/bin/python

import argparse
from errno import ENOENT
from os import path
import sys

import xml.etree.ElementTree as ET

def c_str(s):
    # FIXME
    return '"%s"' % s

class FormatError(Exception):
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
        for elem in root:
            if elem.tag == "import":
                self.import_header(elem.text)
            elif elem.tag == "struct":
                self.add_type(Struct(self, elem))
            elif elem.tag == "union":
                self.add_type(Union(self, elem))
            elif elem.tag == "request":
                self.add_type(Request(self, elem))
            elif elem.tag == "xidtype":
                self.add_type(XIDType(elem))
            elif elem.tag == "xidunion":
                self.add_type(XIDUnion(self, elem))
            elif elem.tag == "enum":
                self.add_type(Enum(self, elem))
            elif elem.tag == "typedef":
                self.types[elem.attrib["newname"]] = (
                    self.get_type(elem.attrib["oldname"]))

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
            raise FormatError, "Type '%s' not found" % wanttype
        if len(gottypes) > 1:
            raise FormatError, "Type '%s' is ambiguous" % wanttype
        return gottypes[0]

    def parse_expression(self, elem):
        if elem.tag == "value":
            return Value(elem)
        elif elem.tag == "bit":
            return Bit(elem)
        else:
            raise Exception, "Unsupported expression type %s" % ET.tostring(elem)

    def xtruss_requestparser(self):
        requests = [r for r in self.types.values() if isinstance(r, Request)]
        requests.sort(key=lambda x: x.opcode)
        return "\n".join([r.xtruss_requestparser() for r in requests])

class PrimitiveTypes(Header):
    primitive_types = [ "BOOL", "BYTE",
                        "CARD8", "CARD16", "CARD32",
                        "INT8", "INT16", "INT32",
                        "char" ]
    def __init__(self):
        self.header_name = "__primitive_types__"
        self.headers = { self.header_name: self }
        self.types = { }
        for typename in self.primitive_types:
            self.types[typename] = PrimitiveType(typename)

class PrimitiveType(object):
    def __init__(self, name):
        self.name = name

class Type(object):
    def __init__(self, elem):
        self.setname(elem)
    def setname(self, elem):
        self.name = elem.attrib["name"]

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
            self.reply = Reply(header, replyelem, self.opcode)
    def xtruss_requestparser(self):
        ret = ("case %s | %s:\n" %
               (self.header.c_tag, str(self.opcode)))
        ret += ("  xlog_request_name(xl, req, %s, TRUE)\n" %
                c_str(self.displayname))
        if self.reply:
            ret += "  req->replies = 1;\n"
        ret += "  break;\n"
        return ret

class Reply(Struct):
    def __init__(self, header, elem, opcode):
        super(Reply, self).__init__(header, elem)
        self.opcode = opcode
    def setname(self, elem):
        pass

class Pad(object):
    def __init__(self, elem):
        self.bytes = elem.attrib["bytes"]
        self.align = 1
        if "align" in elem.attrib: self.align = elem.attrib["align"]

class Field(object):
    def __init__(self, header, elem):
        self.name = elem.attrib["name"]
        self.enum = None
        self.altenum = None
        self.mask = None
        self.altmask = None
        self.type = header.get_type(elem.attrib["type"])
        if "enum" in elem.attrib:
            self.enum = elem.attrib["enum"]
        if "altenum" in elem.attrib:
            self.enum = elem.attrib["altenum"]
        if "mask" in elem.attrib:
            self.enum = elem.attrib["mask"]
        if "altmask" in elem.attrib:
            self.enum = elem.attrib["altmask"]

class FD(object):
    def __init__(self, header, elem):
        self.name = elem.attrib["name"]

class XIDType(Type):
    pass

class XIDUnion(Type):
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
            if elem.tag == "item":
                self.values[item.attrib["name"]] = (
                    header.parse_expression(item[0]))

class Expression(object):
    pass

class Value(Expression):
    def __init__(self, elem):
        self.value = int(elem.text)

class Bit(Value):
    def __init__(self, elem):
        self.value = 1 << int(elem.text)

def main():
    parser = argparse.ArgumentParser(description="xtruss code generator")
    parser.add_argument("source")
    parser.add_argument("-I", dest="include_dir", action='append', default=[])

    global cfg
    cfg = parser.parse_args()
    cfg.include_dir = [path.dirname(cfg.source)] + cfg.include_dir

    print Header(cfg.source).xtruss_requestparser()

try:
    main()
#except Exception as e:
#    exit(e)
except KeyboardInterrupt:
    exit(129)
