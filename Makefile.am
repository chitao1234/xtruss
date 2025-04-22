bin_PROGRAMS = xtruss
xtruss_SOURCES = uxxtruss.c x11fwd.c ux_x11.c timing.c misc.c version.c \
    tree234.c proxy.c uxsel.c uxnet.c uxmisc.c pproxy.c nocproxy.c time.c \
    sshdes.c sshrand.c sshsha.c uxnoise.c
xtruss_LDADD = $(LIBOBJS)
man1_MANS = xtruss.1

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
# xinput      - nested <list>
# xkb         - <popcount>
#             - <sumof>
# xprint      - multple <valueparam>s in a message
# xproto      - supported natively
# xvmc        - <fd>
# xv          - <fd>

XCBINCLUDEDIR = xcb-proto/src

XCBPROTOFILES = $(patsubst %,$(XCBINCLUDEDIR)/%.xml,$(XCBPROTOHDRS))

uxxtruss.o: xtrgen.c
xtrgen.c: xtrgen.py $(XCBPROTOFILES)
	python3 xtrgen.py $(XCBPROTOFILES) > xtrgen.c
