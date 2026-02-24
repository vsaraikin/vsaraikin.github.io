.PHONY: serve diagrams charts build clean

# Run Hugo dev server with drafts
serve:
	hugo server --buildDrafts --disableFastRender

# Regenerate the Excalidraw diagrams (.excalidraw + .svg next to each post).
# Needs the sd_diagram generator and Chrome; see scripts/excalidraw/*.py
diagrams:
	@for f in scripts/excalidraw/*.py; do python3 $$f || exit 1; done

# Regenerate benchmark charts (plain SVG, no dependencies)
charts:
	@python3 scripts/charts.py

# Build production site
build:
	hugo --minify

# Build with drafts
build-drafts:
	hugo --buildDrafts --minify

# Clean generated files
clean:
	rm -rf public/ resources/_gen/
