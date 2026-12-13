# HomeTeX

HomeTeX is a self-hosted LaTeX editor for your home server. Edit `.tex` files in your browser, compile them to PDF and keep your documents on your own storage.

![HomeTeX editor screenshot with LaTeX source and a side-by-side PDF preview](docs/images/hometex-editor.png)

## Development

`client/` and `server/` each have a Makefile with `run`, `tests`, `tests-unit`, `tests-integration`, `format` and `lint`. Run `make help` in either folder for details.

To work on the editor, run `HOMETEX_PASSWORD=<20+ characters> make run` in `server/` and `make run` in `client/`, then open http://localhost:5173 and sign in as `hometex`. Compiling to PDF needs the compiler service, so use Docker Compose for that. `make tests-integration` in `server/` builds and runs the Docker stack.

## License

HomeTeX is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. See [LICENSE](LICENSE) for the full text.
