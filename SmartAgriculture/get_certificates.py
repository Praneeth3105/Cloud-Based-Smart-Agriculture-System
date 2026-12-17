import ssl
import socket

FIREBASE_HOST = "https://st-d5d95-default-rtdb.firebaseio.com"

def get_root(host):
    context = ssl.create_default_context()

    with socket.create_connection((host, 443), timeout=15) as sock:
        with context.wrap_socket(sock, server_hostname=host) as tls:
            chain = tls.get_verified_chain()
            return ssl.DER_cert_to_PEM_cert(chain[-1])

google = "".join(dict.fromkeys([
    get_root("identitytoolkit.googleapis.com"),
    get_root(FIREBASE_HOST)
]))

telegram = get_root("api.telegram.org")

with open("roots.h", "w") as f:
    f.write('#pragma once\n\n')
    f.write('const char* GOOGLE_CA = R"PEM(\n')
    f.write(google)
    f.write(')PEM";\n\n')
    f.write('const char* TELEGRAM_CA = R"PEM(\n')
    f.write(telegram)
    f.write(')PEM";\n')

print("roots.h generated successfully!")