#!/bin/bash
# Invoked by npm from apps/web. Only the loopback listener needs a privileged port.
set -euo pipefail
host=local.babeling.app
dir="$HOME/.config/babeling/local-prod-auth"
export BABELING_LOCAL_PROD_AUTH=1 NEXT_PUBLIC_API_URL=http://127.0.0.1:8102 BABELING_API_PORT=8102
export CORS_ORIGINS="https://$host" BABELING_TLS_DIR="$dir"

# Chromium ignores macOS trust entries with a policy string (-s). The
# hostname belongs in the non-CA certificate's SAN. Check both policies.
trusted() {
  security verify-cert -L -c "$dir/cert.pem" -p ssl >/dev/null 2>&1 &&
    security verify-cert -L -c "$dir/cert.pem" -p ssl -n "$host" >/dev/null 2>&1
}

ready() {
  # The homepage requests the catalog. Wait for FastAPI to serve HTTP first.
  curl -fs --noproxy '*' --max-time 3 http://127.0.0.1:8102/catalog -o /dev/null &&
    trusted &&
    /usr/bin/curl -fs --noproxy '*' --max-time 15 "https://$host/" -o /dev/null
}
case ${1:-} in
  wait)
    for i in {1..120}; do
      if ready; then echo "Babeling ready: https://$host"; exit 0; fi
      sleep 1
    done
    echo "Local HTTPS server or API did not start." >&2; exit 1 ;;
  relay)
    # Bind before dropping privileges. No application code or TLS keys run as root.
    exec sudo -n /usr/bin/python3 -I -S -c '
import os, socket
listener = socket.socket()
listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
listener.bind(("127.0.0.1", 443))
os.setgroups([])
os.setgid(int(os.environ["SUDO_GID"]))
os.setuid(int(os.environ["SUDO_UID"]))
import socketserver, threading
class Forward(socketserver.StreamRequestHandler):
    def handle(self):
        with socket.create_connection(("127.0.0.1", 3443)) as target:
            def copy(source, dest):
                try:
                    while data := source.recv(65536):
                        dest.sendall(data)
                except OSError:
                    pass
                try:
                    dest.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
            threading.Thread(target=copy, args=(self.request, target), daemon=True).start()
            copy(target, self.request)
with socketserver.ThreadingTCPServer(listener.getsockname(), Forward, bind_and_activate=False) as server:
    server.socket.close()
    server.socket = listener
    server.daemon_threads = True
    server.server_activate()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
' ;;
esac

echo "Checking Babeling production auth..."
if ready; then
  echo "Reusing the running server."
  echo "Babeling ready: https://$host"
  exit 0
fi
for port in 3443 8102 443; do
  if nc -z 127.0.0.1 "$port" 2>/dev/null; then
    echo "Port $port is occupied. Stop the earlier run with Ctrl+C before restarting." >&2
    exit 1
  fi
done
if [[ ${NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY:-} != pk_live_* ||
      ${CLERK_SECRET_KEY:-} != sk_live_* ||
      ${CLERK_ISSUER:-} != https://clerk.babeling.app ||
      ${CLERK_JWKS_URL:-} != https://clerk.babeling.app/.well-known/jwks.json ||
      ${CLERK_AUDIENCE:-} != babeling-api ]]; then
  echo "Load Babeling's production Clerk settings in this shell first." >&2
  exit 1
fi
umask 077
mkdir -p "$dir"
if ! openssl x509 -checkend 86400 -noout -in "$dir/cert.pem" >/dev/null 2>&1 || [[ ! -s "$dir/key.pem" ]]; then
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 90 \
    -subj "/CN=$host" -addext "subjectAltName=DNS:$host" -addext "basicConstraints=critical,CA:FALSE" \
    -keyout "$dir/key.pem" -out "$dir/cert.pem"
fi
echo "macOS authorization is needed for local HTTPS on port 443."
sudo -v
if ! grep -Eq '^127\.0\.0\.1[[:space:]]+local\.babeling\.app([[:space:]]|$)' /etc/hosts; then
  echo "Adding $host to /etc/hosts"
  printf '\n127.0.0.1 local.babeling.app # Babeling dev\n' | sudo /usr/bin/tee -a /etc/hosts >/dev/null
fi
if ! trusted; then
  # Only install our single-host, non-CA server certificate.
  if [[ $(openssl x509 -in "$dir/cert.pem" -noout -ext subjectAltName | xargs) != "X509v3 Subject Alternative Name: DNS:$host" ]] ||
     ! openssl x509 -in "$dir/cert.pem" -noout -ext basicConstraints | grep -q 'CA:FALSE'; then
    echo "Unexpected certificate in $dir. Refusing to change trust." >&2
    exit 1
  fi
  echo "Updating SSL trust for the $host server certificate in your login keychain."
  security add-trusted-cert -r trustRoot -p ssl -k "$HOME/Library/Keychains/login.keychain-db" "$dir/cert.pem"
  if ! trusted; then
    echo "The login keychain did not accept the certificate for SSL." >&2
    exit 1
  fi
fi
echo "Using production Clerk. Changes to your live account and connected database persist."
exec concurrently --kill-others-on-fail --names web,api,https,check \
  'NODE_OPTIONS=--dns-result-order=ipv4first next dev -H localhost -p 3443 --experimental-https --experimental-https-key "$BABELING_TLS_DIR/key.pem" --experimental-https-cert "$BABELING_TLS_DIR/cert.pem"' \
  'npm:dev:api' 'bash ../../scripts/dev-prod-auth.sh relay' 'bash ../../scripts/dev-prod-auth.sh wait'
