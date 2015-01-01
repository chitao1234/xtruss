# Makefile for xtruss.

prefix = /usr/local
bindir = $(prefix)/bin
mandir = $(prefix)/man
man1dir = $(mandir)/man1

INSTALL = install

CFLAGS = -Wall $(XFLAGS)

-include Makefile.local

XTRUSS_MODULES := uxxtruss x11fwd ux_x11 timing misc version tree234 proxy uxsel uxnet uxmisc pproxy nocproxy time sshdes sshrand sshsha uxnoise
XTRUSS_OBJS := $(patsubst %,%.o,$(XTRUSS_MODULES))

ALLMODULES := $(sort $(XTRUSS_MODULES))
ALLOBJS := $(patsubst %,%.o,$(ALLMODULES))
ALLDEPS := $(patsubst %,%.d,$(ALLMODULES))

BINARIES = xtruss

binaries: $(BINARIES)

xtruss: $(XTRUSS_OBJS)
	gcc $(LFLAGS) -o xtruss $(XTRUSS_OBJS)

configure: configure.ac
	aclocal
	autoconf
	@# autoheader # reinstate if we need a config.h
	automake -a --foreign

INTERNALFLAGS=#

$(ALLOBJS): %.o: %.c
	gcc $(CFLAGS) -MM $*.c > $*.d
	gcc $(CFLAGS) $(INTERNALFLAGS) -c $*.c

XCBPROTOHDRS = composite damage dpms dri2 screensaver shape sync xc_misc xevie xf86dri \
	xf86vidmode xfixes xinerama xselinux xtest

# XCB headers that we don't (yet) use and the features they need:
# bigreq      - supported natively
# dri3        - <fd>
# ge          - supported natively
# glx         - type="double"
# present     - <field type="CARD64">
# randr       - <xidtype name="OUTPUT" />
#             - <xidtype name="MODE" />
#             - <xidtype name="CRTC" />
#             - <xidtype name="PROVIDER" />
#             - nested <list>
# record      - <xidtype name="CONTEXT" />
#             - nested <list>
# render      - supported natively
# res         - nested <list>
# shm         - supported natively
# xinput      - <fieldref> to <case> field
# xkb         - <popcount>
#             - <switch>
# xprint      - multple <valueparam>s in a message
# xproto      - supported natively
# xvmc        - <fd>
# xv          - <fd>

XCBPROTODIR = xcb-proto

XCBPROTOFILES = $(patsubst %,$(XCBPROTODIR)/src/%.xml,$(XCBPROTOHDRS))

uxxtruss.o: xtrgen.c
xtrgen.c: xtrgen.py $(XCBPROTOFILES)
	python xtrgen.py $(XCBPROTOFILES) > xtrgen.c

MANPAGES = xtruss.1

doc: $(MANPAGES)
$(MANPAGES): %.1: %.but
	halibut --man=$*.1 $*.but

clean:
	rm -f $(ALLOBJS) $(ALLDEPS) $(MANPAGES) $(BINARIES)

spotless: clean
	rm -f config.h config.h.in config.log config.status configure
	rm -f depcomp install-sh missing stamp-h1
	rm -f Makefile.in aclocal.m4 build.log
	rm -rf autom4te.cache .deps build.out

-include $(ALLDEPS)
