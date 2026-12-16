FRAMEWORKS = -F/System/Library/PrivateFrameworks -framework MultitouchSupport -framework CoreFoundation -framework IOKit

all: happlay .venv

happlay: happlay.c synth.h haptic.h
	clang -O2 -Wall -o $@ happlay.c $(FRAMEWORKS)

.venv: requirements.txt
	python3 -m venv .venv
	.venv/bin/pip install -q -r requirements.txt
	touch .venv

clean:
	rm -rf happlay .venv

.PHONY: all clean

eval-deps: .venv
	.venv/bin/pip install -q -r eval/requirements.txt

.PHONY: eval-deps
