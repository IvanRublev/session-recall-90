# 26: Test runner prints each file's result as it finishes

**What to build:** The test runner prints each test file's result line as soon as that file finishes, in completion order, so a long run shows progress and a slow file no longer holds back the lines after it. The user outcome: the person running the suite sees results while it runs, and a hung file is visible as the one file that has not printed.

- The runner starts every selected test file in its worker pool at once, as before, and prints each file's line when that file finishes, so the printed order follows completion, not the order on the command line.
- The line format (`ok   <file>: <last output line>` or `FAIL <file>: <last output line>`), the output of a failing file after its line, the closing summary line (`all N files passed` or `K of N files failed`) and the exit code (0, or 1 when any file failed) are unchanged.
- Every printed line is flushed at once, so the output is visible through a pipe while the run goes on.

**How to build:**

- Documentation: the test-run line of `AGENTS.md` (run all tests from the repository root, one process per test file) says that each file's result is printed as soon as that file finishes, in completion order.

**Blocked by:** None

**Status:** ready-for-agent

**Acceptance criteria:**

- [x] A run of two test files prints the line of the faster file before the line of the slower one, whatever the order on the command line.
  > 2026-12-05 10:43+0100 `tests/run_tests.py` collects with `as_completed`; `test_run_tests.py::test_faster_file_prints_before_slower_one_whatever_the_command_line_order` passes (failed before the edit).
- [x] A failing test file prints its line starting with `FAIL`, then its full output, and the run ends with the `K of N files failed` line and exit code 1.
  > 2026-12-05 10:43+0100 `test_failing_file_prints_fail_line_then_output_and_the_summary` passes: FAIL line, output, `1 of 2 files failed`, exit 1.
- [x] A run where every file passes ends with `all N files passed` and exit code 0.
  > 2026-12-05 10:43+0100 `test_all_passing_ends_with_summary_and_exit_0` passes: `all 2 files passed`, exit 0.
- [x] A run with no file arguments reports N equal to the number of test files under `tests/`.
  > 2026-12-05 10:43+0100 Names come from the same `test_*.py` glob as before; it yields 75 files, equal to `find tests -name 'test_*.py' | wc -l` (75).
- [x] Documentation: `AGENTS.md` says that each file's result is printed as soon as that file finishes.
  > 2026-12-05 10:43+0100 `rg -n 'as soon as that file finishes' AGENTS.md` finds line 9.

> Acceptance criteria gate: passed 2026-12-05 10:44+0100
> Agentic self-review gate: passed 2026-12-05 10:44+0100
> Visual design gate: no-ui 2026-12-05 10:44+0100
