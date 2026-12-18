LATEXMK ?= latexmk

.PHONY: pdf clean

pdf:
	$(LATEXMK) -pdf -interaction=nonstopmode -halt-on-error main.tex

clean:
	$(LATEXMK) -C
