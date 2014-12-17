#! /usr/bin/python

import argparse
from errno import ENOENT
from os import path
import sys

import xml.etree.ElementTree as ET

def cstr(s):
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
        self.headers = { self.header_name: self }
        if self.header_name != "xproto":
            self.import_header("xproto")
        self.types = { }
        for elem in root:
            if elem.tag == "import":
                self.import_header(elem.text)
            elif elem.tag == "xidtype":
                self.add_type(XIDType(elem))

    def import_header(self, other_header):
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

class Type(object):
    def __init__(self, elem):
        self.name = elem.attrib["name"]

class XIDType(Type):
    pass

def main():
    parser = argparse.ArgumentParser(description="xtruss code generator")
    parser.add_argument("source")
    parser.add_argument("-I", dest="include_dir", action='append', default=[])

    global cfg
    cfg = parser.parse_args()
    cfg.include_dir = [path.dirname(cfg.source)] + cfg.include_dir
    print Header(cfg.source).types

try:
    main()
except Exception as e:
    exit(e)
except KeyboardInterrupt:
    exit(129)
