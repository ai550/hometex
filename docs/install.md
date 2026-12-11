# Install HomeTeX on a home server

This preview runs one private, text-only workspace with server-side PDF builds. It does not yet support separate users or projects, file uploads, Markdown/HTML export, or automatic bibliography/multiple-pass builds. You can create a second TeX text file and include it from the main file. An internet connection is needed to build the container images initially; the running compiler has no network access.

## Start on the server

Install Docker Engine and the Docker Compose plugin first. From the HomeTeX checkout, generate a private password without overwriting an existing configuration:

~~~sh
test -e .env || (umask 077; printf 'HOMETEX_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose up --build -d
docker compose ps
~~~

HomeTeX binds to 127.0.0.1:8787 by default. The username is hometex and the password is the value in the private .env file. Do not add that file to Git. To use HomeTeX from another machine, first open an SSH tunnel using your existing NUC account and address:

~~~sh
ssh -N -L 8787:127.0.0.1:8787 YOUR_NUC_USER@YOUR_NUC_IP
~~~

Then open http://localhost:8787 on that device. If you need direct home-LAN browser access, configure a trusted HTTPS reverse proxy on the NUC that forwards to localhost:8787, and keep the app port loopback-only. Do not port-forward this app, expose it to the public internet, or use plain HTTP for passwords over the LAN. Avoid sending the tunnel or HTTP port across an untrusted network. The preview is for your own trusted documents, not hostile TeX from arbitrary users.

## First test

1. Sign in, edit the fictional sample, then click **Save**. Reload and verify that the edit survived.
2. Click **Compile**. Open the PDF preview and try downloading it.
3. Introduce a simple typo such as removing the last brace from the document-ending command and compile again. The build log should explain the error and the last good preview should stay on screen. Undo the typo.
4. During restart testing, use **Save** first. After a restart the source persists, but the browser needs a fresh compile to create a new preview.

The source is in the Compose data volume. Back up that volume regularly. Stop services with docker compose down; do not pass -v to the command unless you intentionally want to remove stored data.

## Compiler isolation

The web service and compiler run as non-root, with read-only roots and no added capabilities. The compiler has no network interface other than loopback, no host or Docker socket mounts and no access to the project data volume. The services exchange only bounded build requests and results through a separate, size-limited temporary volume. The compiler uses a per-build temporary working directory, disables TeX shell escape, limits file access and caps build time and resources. Keep these restrictions enabled. These measures reduce risk; they do not make arbitrary untrusted documents safe.
