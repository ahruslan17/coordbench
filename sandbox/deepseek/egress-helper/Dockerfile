# E12.2 §2: short-lived privileged helper for host iptables rules.
#
# The host user is in group docker but has no sudo; egress.py runs iptables
# through this container with --net=host --cap-add NET_ADMIN. Built and tagged
# by ../build.sh as coordbench-egress-helper:<content hash>.
FROM alpine:3.20@sha256:d9e853e87e55526f6b2917df91a2115c36dd7c696a35be12163d44e6e2a4b6bc

# Version pinned to the one resolved from the alpine 3.20 repository at build time.
RUN apk add --no-cache iptables=1.8.10-r3 iproute2=6.9.0-r0

ENTRYPOINT ["iptables"]
