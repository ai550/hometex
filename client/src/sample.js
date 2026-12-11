export const mainFile = {
  id: 'main',
  name: 'Main.tex',
  source: String.raw`\documentclass[11pt]{article}
\usepackage[margin=1in]{geometry}
\usepackage{enumitem}
\usepackage{titlesec}
\usepackage{hyperref}

\titleformat{\section}{\Large\bfseries}{}{0pt}{}
\titlespacing*{\section}{0pt}{1.2em}{0.6em}
\setlength{\parindent}{0pt}
\setlength{\parskip}{0.25em}

\begin{document}
\begin{center}
  {\LARGE\bfseries Morgan Lee}\\[2pt]
  {\Large Software Engineer}
\end{center}

\vspace{0.6em}\hrule\vspace{0.8em}

\section*{Summary}
Software engineer with 8+ years of experience building reliable, scalable applications. Focused on clean design, practical solutions, and long-term maintainability.

\section*{Skills}
\begin{description}[leftmargin=1.2em,labelsep=0.5em]
  \item[Languages:] Python, SQL, JavaScript, Go
  \item[Frameworks:] FastAPI, React, PostgreSQL
  \item[Tools:] Docker, Git, Linux, AWS
\end{description}

\section*{Experience}
\textbf{Software Engineer} \hfill 2021 -- Present\\
Built and maintained backend services and data pipelines supporting core product features.
\begin{itemize}[leftmargin=1.2em]
  \item Designed and implemented scalable APIs and ETL workflows.
  \item Improved reliability and performance through testing and observability.
  \item Collaborated with product and data teams to deliver new capabilities.
\end{itemize}

\section*{Education}
\textbf{B.S. in Computer Science,} State University \hfill 2013 -- 2017

\end{document}
`,
}

export const bibliographyFile = {
  id: 'references',
  name: 'References.bib',
  source: `@book{lamport1994,
  author    = {Leslie Lamport},
  title     = {LaTeX: A Document Preparation System},
  publisher = {Addison-Wesley},
  year      = {1994}
}
`,
}

export const assetFile = {
  id: 'asset-notes',
  folderId: 'assets',
  name: 'README.md',
  source: '# Assets\n\nProject images and other document attachments go here.\n',
}
