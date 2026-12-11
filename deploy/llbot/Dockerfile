FROM mirror.ccs.tencentyun.com/library/node:24-alpine

RUN set -eux; \
    sed -i 's|https\?://dl-cdn.alpinelinux.org|https://mirrors.cloud.tencent.com|g' /etc/apk/repositories; \
    apk add --no-cache tzdata unzip ca-certificates; \
    ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime; \
    echo "Asia/Shanghai" > /etc/timezone

ENV TZ=Asia/Shanghai
ENV LLBOT_CONTAINER=1

WORKDIR /app/llbot

COPY startup.sh /startup.sh
RUN chmod +x /startup.sh

COPY LuckyLillia.zip /app/llbot.zip
RUN set -eux; \
    unzip /app/llbot.zip -d /app/llbot; \
    rm /app/llbot.zip

VOLUME ["/app/llbot/data"]

ENTRYPOINT ["/startup.sh"]
CMD []
