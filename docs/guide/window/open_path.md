# Opening Files and Folders

Opening a file in its default application, or a folder in the file manager,
takes a different API on each OS. `nv.Desktop.open(path)` is one API that
works on every desktop OS.

The runnable demo is at [`samples/window/open_path.py`](https://github.com/yuksblog/nuiitivet/blob/main/samples/window/open_path.py).

## Open a file or a folder

A file path opens the file in its default application.

```python
nv.Desktop.open("exports/report.txt")
```

A folder path opens the folder in the file manager.

```python
nv.Desktop.open("exports")
```

## What it refuses

- On Linux without `xdg-open`, the call raises `OSError`. Install the
  `xdg-utils` package.
