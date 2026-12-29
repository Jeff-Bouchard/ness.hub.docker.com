# A Debian desktop as small as it gets: a browser, a window manager, a mouse.   --build-arg BROWSER=chromium|brave
ARG R=trixie
FROM debian:${R}
ARG BROWSER=chromium
RUN apt-get update -q && apt-get install -y -q --no-install-recommends xvfb xauth openbox xdotool x11-utils imagemagick dbus procps curl ca-certificates python3 python3-websocket fonts-dejavu-core locales >/dev/null \
 && sed -i 's/# fr_FR.UTF-8/fr_FR.UTF-8/' /etc/locale.gen && locale-gen >/dev/null
RUN if [ "$BROWSER" = brave ]; then \
      curl -fsSLo /usr/share/keyrings/brave-browser-archive-keyring.gpg https://brave-browser-apt-release.s3.brave.com/brave-browser-archive-keyring.gpg \
      && echo "deb [signed-by=/usr/share/keyrings/brave-browser-archive-keyring.gpg] https://brave-browser-apt-release.s3.brave.com/ stable main" > /etc/apt/sources.list.d/brave.list \
      && apt-get update -q && apt-get install -y -q --no-install-recommends brave-browser >/dev/null; \
    else apt-get install -y -q --no-install-recommends chromium >/dev/null; fi
RUN useradd -m -s /bin/bash ann && mkdir -m 777 /shots
