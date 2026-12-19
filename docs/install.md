# Install HomeTeX on a home server

This preview gives each account private, text-only workspaces with server-side PDF builds. A workspace holds projects, and each project is one TeX document with its supporting files: create more TeX text files, and a .bib file, and include them from the main file. After signing in you see your workspaces; open one to see its projects, and open a project to edit and compile it. Workspaces and projects can be created, renamed and deleted from those pages; deleting one removes everything in it. File uploads and Markdown/HTML export are not supported yet.

Builds use [Tectonic](https://tectonic-typesetting.github.io/), which runs as many passes as a document needs and runs BibTeX itself. An internet connection is needed to build the container images initially; the running compiler has no network access. So while the image is built, Tectonic caches the TeX packages and fonts that common documents use (the files in server/tectonic list them), and a build can use only those. If a document needs a package that is not cached, the build log says the file was not found: add a `\usepackage` line for it to server/tectonic/warmup.tex and rebuild the image.

## Start on the server

Install Docker Engine and the Docker Compose plugin first. From the HomeTeX checkout, generate a private password without overwriting an existing configuration:

~~~sh
test -e .env || (umask 077; printf 'HOMETEX_PASSWORD=%s\n' "$(openssl rand -hex 24)" > .env)
docker compose up --build -d
docker compose ps
~~~

HomeTeX binds to 127.0.0.1:8787 by default. On first start it creates the account hometex, with the password from the private .env file. Do not add that file to Git. After that first start the password lives in HomeTeX's database, so changing .env no longer changes it: use the account commands below. To use HomeTeX from another machine, first open an SSH tunnel using your existing NUC account and address:

~~~sh
ssh -N -L 8787:127.0.0.1:8787 YOUR_NUC_USER@YOUR_NUC_IP
~~~

Then open http://localhost:8787 on that device. If you need direct home-LAN browser access, configure a trusted HTTPS reverse proxy on the NUC that forwards to localhost:8787, and keep the app port loopback-only. Do not port-forward this app, expose it to the public internet, or use plain HTTP for passwords over the LAN. Avoid sending the tunnel or HTTP port across an untrusted network. The preview is for your own trusted documents, not hostile TeX from arbitrary users.

## Accounts

Each account has its own workspaces, which other accounts cannot see. Manage accounts from the server:

~~~sh
docker compose exec web python manage.py createsuperuser   # add an account
docker compose exec web python manage.py changepassword hometex
~~~

Sessions last 14 days. **Sign out** is the last button in the top bar (on phones, at the end of the Files/Editor/Preview row).

## Reverse proxy settings

Behind an HTTPS reverse proxy, tell HomeTeX the address people use, in .env:

~~~sh
HOMETEX_ALLOWED_HOSTS=hometex.home.example
HOMETEX_CSRF_TRUSTED_ORIGINS=https://hometex.home.example
HOMETEX_BEHIND_TLS_PROXY=1
~~~

The proxy must send X-Forwarded-Proto. HOMETEX_BEHIND_TLS_PROXY also marks the session cookies Secure.

## Logs

Both services log to their container's output:

~~~sh
docker compose logs -f            # both services
docker compose logs -f compiler   # only builds
~~~

- **hometex.request:** one line per request with the method, path, status and duration.
- **hometex.account:** sign-ins, failed sign-ins and sign-outs.
- **hometex.build** and **hometex.compiler:** each build's start, result and duration, and problems between the two services. Both use the same build ID.
- **django.request:** unexpected server errors, with a traceback.

The logs leave out passwords, cookies, query strings and the text of your documents. A failed sign-in names the account only if it exists. To see why a document does not build, read the build log in the editor.

Set HOMETEX_LOG_LEVEL in .env to change how much HomeTeX logs: INFO (the default), or WARNING to keep only problems, such as failed sign-ins and failed builds. Then run docker compose up -d.

## Upgrading from the single-password version

Rebuild and start as usual. On first start the new server creates its database in the data volume, creates the hometex account from HOMETEX_PASSWORD, imports the saved project.json into that account as the project "Imported project" in the workspace "My workspace", and renames the file to project.json.imported. Then sign in with the same username and password as before.

Upgrading from a version with one project per account (before workspaces) needs no action either: on first start each account's project moves into a new workspace, "My workspace", as "Main project", with its files and revision unchanged. Rename them from the home page.

## First test

1. Sign in as hometex, edit the fictional sample, then click **Save**. Reload and verify that the edit survived.
2. Click **Compile**. Open the PDF preview and try downloading it.
3. Introduce a simple typo such as removing the last brace from the document-ending command and compile again. The build log should explain the error and the last good preview should stay on screen. Undo the typo.
4. During restart testing, use **Save** first. After a restart the source persists, but the browser needs a fresh compile to create a new preview.

Accounts and sources are in a SQLite database in the Compose data volume. Back up that volume regularly, ideally while HomeTeX is stopped. Stop services with docker compose down; do not pass -v to the command unless you intentionally want to remove stored data.

## Compiler isolation

The web service and compiler run as non-root, with read-only roots and no added capabilities. The compiler has no network interface other than loopback, no host or Docker socket mounts and no access to the project data volume. The services exchange only bounded build requests and results through a separate, size-limited temporary volume. The compiler uses a per-build temporary working directory, runs Tectonic in its untrusted mode (no shell escape) against its read-only cache, and caps build time and resources. Unlike pdfLaTeX, Tectonic can read files by absolute path; inside the compiler container that is the image's own files and the build's own request, since builds run one at a time. Keep these restrictions enabled. These measures reduce risk; they do not make arbitrary untrusted documents safe.
