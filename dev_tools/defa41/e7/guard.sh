#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# Runs only inside a private container network namespace, before the app.
set -eu
test "$(id -u)" = 0
extra=
if [ "${E7_ROLE}" = auto-ontology ]; then
    test "$(getent hosts host.docker.internal | awk 'NR==1{print $1}')" = 172.17.0.1
    extra="ip daddr 172.17.0.1 tcp dport 11434 accept"
fi
service_rules=
case "$E7_ROLE" in
  auto-ontology) peer=ingestion-service; port=3002 ;;
  auto-ontology-frontend) peer=auto-ontology; port=3001 ;;
  *) peer= ;;
esac
if [ -n "$peer" ]; then
    address=$(getent ahostsv4 "$peer" | awk 'NR==1{print $1}')
    case "$address" in
        172.25.*) printf "\n%s %s\n" "$address" "$peer" >> /etc/hosts; service_rules="ip daddr $address tcp dport $port accept" ;;
        "" ) : ;;
        *) exit 3 ;;
    esac
fi
test "$(getent ahostsv4 postgres | awk 'NR==1{print $1}')" = 172.25.0.2
printf "\n172.25.0.2 postgres\n" >> /etc/hosts
/filter/ld-linux-x86-64.so.2 --library-path /filter /filter/nft -f - <<RULES
table inet e7 {
 chain output {
 type filter hook output priority 0; policy drop;
 oifname "lo" ip daddr 127.0.0.1 accept
 oifname "lo" ip6 daddr ::1 accept
 ct state established,related accept
 ip daddr 172.25.0.2 tcp dport 5432 accept
 $service_rules
 $extra
 counter reject
 }
}
RULES
export HOME=/tmp/e7-home
install -d -m 0700 -o 1000 -g 1000 "$HOME"
exec setpriv --reuid 1000 --regid 1000 --clear-groups --bounding-set=-all --no-new-privs "$@"
