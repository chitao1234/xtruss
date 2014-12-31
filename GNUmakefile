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

XCBPROTOHDRS = dpms dri2 res shape xc_misc xevie xf86dri \
	xf86vidmode xinerama xselinux xtest

# XCB headers that we don't (yet) use and the features they need:
# bigreq      - supported natively
# damage      - <xidtype name="REGION" />
#             - <xidtype name="DAMAGE" />
# composite   - <xidtype name="REGION" />
# dri3        - <fd>
# ge          - supported natively
# glx         - type="double"
# present     - <switch>
#             - <event xge="true">
# randr       - <xidtype name="OUTPUT" />
#             - <xidtype name="MODE" />
#             - <xidtype name="CRTC" />
#             - <xidtype name="PROVIDER" />
#             - <fieldref>length</fieldref>
# record      - <xidtype name="CONTEXT" />
#             - <fieldref>length</fieldref>
# render      - supported natively
# screensaver - <valueparam>
# shm         - supported natively
# sync        - <switch>
# xfixes      - <fieldref>length</fieldref>
#             - <xidtype name="REGION" />
#             - <xidtype name="BARRIER" />
# xinput      - <switch>
#             - <event xge="true">
# xkb         - <popcount>
# xprint      - <valueparam>
# xproto      - supported natively
# xvmc        - <fd>
# xv          - <fd>

XCBPROTODIR = xcb-proto

XCBPROTOFILES = $(patsubst %,$(XCBPROTODIR)/src/%.xml,$(XCBPROTOHDRS))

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
