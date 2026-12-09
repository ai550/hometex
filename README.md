# knutex

knutex is a planned self-hosted LaTeX editor for a home server. Edit documents from a browser, build them on the server and keep the source files and outputs on storage you control. The aim is an Overleaf-style editing loop with a local deployment, not a hosted service.

## Design

- **Backend service:** The core of knutex. It takes a .tex entry point and its project files, runs a build or export and returns the output and diagnostics. The browser is one client of this service, not where compilation happens.
- **Web UI:** Lives in the same repository. It will provide editing, PDF preview, build logs and downloads.
- **Packaging and storage:** Ship the service and UI together as one self-hosted app for a home server, in the spirit of LibriVine and Jellyfin. Keep projects and build outputs in a persistent local data directory outside the application bundle.

## Output targets

| Target | Approach |
| --- | --- |
| PDF | Compile the LaTeX project and return the PDF and compiler log. |
| HTML | Export supported LaTeX constructs as a readable web page. |
| Markdown | Export supported LaTeX constructs as structured text. |

HTML and Markdown are conversion targets, not substitutes for the PDF compiler. Custom macros and layout-heavy documents may not convert faithfully.

## Proposed repository layout

- **backend/**: build API, compiler and export workers, diagnostics and project storage
- **web/**: browser editor and preview
- **deploy/**: home-server packaging and configuration

## First milestone

Build the service first: compile one sample .tex file into a PDF and return a useful log when the build fails. Run builds in an isolated, resource-limited worker with no shell escape or network access. Then wire up the browser editor and preview, and add HTML and Markdown export once the PDF path works.

**Status:** Repository setup and design notes only. No application code or deployment yet.
