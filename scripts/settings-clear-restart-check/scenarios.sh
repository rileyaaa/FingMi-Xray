#!/usr/bin/env bash
# Called by the checked SDK/host runners with only controlled Java classes.
set -euo pipefail
umask 077
if [[ $# != 7 ]]; then
  echo "usage: $0 JAVA NO_INET_LAUNCHER HOST_JARS HISTORICAL_CLASSES CANDIDATE_CLASSES OLD_CONTROL_CLASSES_OR_- OWNED_WORK" >&2
  exit 2
fi
java=$1; no_inet=$2; jars=$3; old=$4; candidate=$5; control=$6; owned=$7
cohort=$(mktemp -d -- "$owned/clear-cases.XXXXXXXX")
trap 'rm -rf -- "$cohort"' EXIT
invoke() {
  timeout -k 2 12 python3 -I "$no_inet" "$java" -cp "$1:$jars" \
    com.fingmi593.tv.RestartWitness "$2" "$cohort/$3"
}
halt() {
  local expected=$1; shift
  local rc=0
  invoke "$@" || rc=$?
  if [[ $rc != "$expected" ]]; then echo "wrong interruption status: $rc expected $expected" >&2; exit 9; fi
  echo "PASS $2 process_exit=$rc"
}
for case in healthy start-stop before-delete after-delete failed-delete noop-delete failed-final failed-rollback unchanged-rollback throwing-rollback malformed; do
  mkdir "$cohort/$case"
  invoke "$old" seed "$case"
done
mkdir "$cohort/blank" "$cohort/rules"
# A fresh JVM per step: saved preset/custom union -> failed toggle and
# rollback -> successful custom-only edit -> re-open without rewriting.
for step in rules-on rules-rollback rules-off rules-reopen; do
  invoke "$candidate" "$step" rules
done
# A second failed operation must roll back to the last durable state, not
# the rejected in-process edit from the first failed rollback.
for mode in unchanged throwing; do
  mkdir "$cohort/rules-$mode" "$cohort/clear-$mode"
  invoke "$candidate" rules-on "rules-$mode"
  invoke "$candidate" "rules-retry-$mode" "rules-$mode"
  invoke "$candidate" rules-check-after-retry "rules-$mode"
  invoke "$old" seed "clear-$mode"
  invoke "$candidate" "clear-retry-$mode" "clear-$mode"
  invoke "$candidate" check-pending-no-key "clear-$mode"
  invoke "$candidate" retry "clear-$mode"
done
invoke "$candidate" read-old healthy
invoke "$candidate" healthy-clear healthy
invoke "$candidate" blank-clear blank
invoke "$candidate" first-commit-error start-stop
invoke "$candidate" read-old start-stop
halt 91 "$candidate" interrupt-before before-delete
invoke "$candidate" check-pending-key before-delete
invoke "$candidate" retry before-delete
invoke "$candidate" read-old before-delete
halt 92 "$candidate" interrupt-after after-delete
invoke "$candidate" check-pending-no-key after-delete
invoke "$candidate" retry after-delete
invoke "$candidate" key-error failed-delete
invoke "$candidate" check-pending-key failed-delete
invoke "$candidate" retry failed-delete
invoke "$candidate" key-noop noop-delete
invoke "$candidate" check-pending-key noop-delete
invoke "$candidate" retry noop-delete
invoke "$candidate" final-commit-error failed-final
invoke "$candidate" check-pending-no-key failed-final
invoke "$candidate" retry failed-final
invoke "$candidate" final-rollback-error failed-rollback
invoke "$candidate" check-pending-no-key failed-rollback
invoke "$candidate" retry failed-rollback
invoke "$candidate" final-unmodified-rollback-error unchanged-rollback
invoke "$candidate" check-pending-no-key unchanged-rollback
invoke "$candidate" retry unchanged-rollback
invoke "$candidate" final-throwing-rollback-error throwing-rollback
invoke "$candidate" check-pending-no-key throwing-rollback
invoke "$candidate" retry throwing-rollback
invoke "$candidate" damaged-marker malformed
invoke "$candidate" retry malformed
if [[ $control != - ]]; then
  mkdir "$cohort/original"
  invoke "$old" seed original
  halt 91 "$control" interrupt-before original
  invoke "$control" observe-baseline original
fi
