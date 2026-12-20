# System

## System

The framework runs an app's Python code as a desktop app or on a page in a
browser. A coding agent reads and drives the app while it runs.

### Structure

The processes of the framework, and who reaches whom.

```mermaid
flowchart LR
    agent[the coding agent]
    os[the OS]
    browser[the browser]
    hosts[the download hosts]
    fileserver[a file server]
    subgraph F[the framework]
        clients[the dev clients]
        app[the app's process]
        workers[the workers]
        tools[the web tools]
    end

    clients --> app
    app --> workers & tools

    agent --> clients
    app --> os & browser & fileserver & hosts
    workers --> tools & fileserver & hosts
    tools <--> browser
    tools --> hosts

    classDef endpoint fill:none
    class agent,os,browser,hosts,fileserver endpoint
```

| Box | Role |
| --- | --- |
| the dev clients | the processes that carry a coding agent's requests to an app running on the desktop: the MCP server, and the subcommands of the dev CLI that talk to a running app ([DEV_BRIDGE.md](DEV_BRIDGE.md)) |
| the app's process | the process that runs the app's code and draws its windows: a Python process on the desktop, and a page in a browser, where Pyodide runs the code ([APP_WINDOW.md](APP_WINDOW.md), [HOT_RELOAD.md](HOT_RELOAD.md), [DEV_BRIDGE.md](DEV_BRIDGE.md), [WEB_TARGET.md](WEB_TARGET.md)) |
| the workers | the processes that run the app's worker functions: child processes for those marked `process` on the desktop, and the page's Web Workers for every one in a browser ([WORKER_AND_SERVER_FUNCTIONS.md](WORKER_AND_SERVER_FUNCTIONS.md)) |
| the web tools | the process that puts an app on a page in a browser, served with the app's server functions or written as a site ([WEB_TARGET.md](WEB_TARGET.md)) |
| the coding agent | the agent that edits the app's code, and reads and drives the running app through the dev clients |
| the OS | the desktop's window system and services, such as the clipboard, the notifications, the tray and the editor a source jump opens |
| the browser | the browser that loads a page and runs it, with its canvas and its input |
| the download hosts | the hosts that Pyodide, CanvasKit, the app's packages and the fonts are downloaded from |
| a file server | any server that serves a page written as a site |

### Rules

- In a browser, the app's process and the workers ask the server of their
  page, the web tools or a file server, for nothing but the site's files
  and the call route.
- The app's process and the workers name each file of a site, and the call
  route, by a URL relative to the page.
- The dev clients reach the app's process on the loopback address only.
