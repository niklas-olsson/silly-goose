ifneq ($(filter report,$(MAKECMDGOALS)),)
REPORT_COMMAND :=
$(info $(shell python3 -I -B tooling/report-label.py))
endif
