#!/usr/bin/env bash
# Work out which apps a change actually touches, so a one-line edit to one
# app does not rebuild every image in the repository.
#
# Reads the changed paths on stdin, one per line, and writes two GitHub
# Actions outputs:
#
#     build=[{"app":...,"arch":...,"platform":...}, ...]
#     test=["app", ...]
#
# Everything is selected when the change is not confined to apps - a
# workflow edit, this script - because such a change can affect any of
# them. Two shared files are narrowed instead: an edit to the matrix selects
# only the apps whose entries it added or changed (needs BASE_SHA), and
# repository-level docs (root *.md, LICENSE, repository.yaml) select nothing.
# Tests: .github/scripts/test-select-matrix.sh The caller also sets SELECT_ALL=true for a manual run,
# where the point is to prove the whole repository still builds rather than
# to be quick.
#
# Selecting too much costs CI minutes. Selecting too little means a broken
# image merges, so every case that is not clearly confined to one app
# resolves to everything.
set -euo pipefail

matrix_file=${MATRIX_FILE:-.github/matrix.json}
select_all=${SELECT_ALL:-false}
# Apps are directories holding a config.yaml. Resolved against the checkout
# rather than the matrix so a *newly added* app directory is recognised.
repo_root=${REPO_ROOT:-.}
# The commit the change is measured against, so an edit to the matrix itself
# can be narrowed to the apps whose entries it touched.
base_sha=${BASE_SHA:-}

# Print the apps whose build entries or test membership differ between the
# base commit's matrix and the current one, one per line. Fails (so the
# caller selects everything) when the old matrix cannot be read, or when
# anything other than those lists and the inert _comment changed.
changed_matrix_apps() {
    local old
    [ -n "${base_sha}" ] || return 1
    old=$(git -C "${repo_root}" show "${base_sha}:.github/matrix.json" 2>/dev/null) || return 1
    jq -r -n --argjson o "${old}" --slurpfile n "${matrix_file}" '
        ($n[0]) as $n
        | if ($o | del(.build, .test, ._comment)) != ($n | del(.build, .test, ._comment))
          then error("matrix changed outside build/test") else . end
        | def entries($m; $a): [$m.build[] | select(.app == $a)] | sort_by(.arch, .platform);
          def tested($m; $a): ($m.test | index($a)) != null;
          [$o.build[].app, $n.build[].app, $o.test[], $n.test[]] | unique[]
        | select(entries($o; .) != entries($n; .) or tested($o; .) != tested($n; .))
    '
}

changed=$(cat || true)

apps=""
if [ "${select_all}" != "true" ]; then
    if [ -z "${changed//[[:space:]]/}" ]; then
        # No changed paths at all: nothing to prove.
        select_all=false
    else
        while IFS= read -r path; do
            [ -n "${path}" ] || continue
            case "${path}" in
                .github/matrix.json)
                    # Adding or changing one app's entries needs only that app.
                    if matrix_apps=$(changed_matrix_apps); then
                        apps="${apps}${matrix_apps}"$'\n'
                        continue
                    fi
                    select_all=true
                    break
                    ;;
                *.md | LICENSE | repository.yaml)
                    # Repository-level docs and store metadata: no image or
                    # test reads them. (An app's own *.md has a slash and is
                    # handled below.)
                    if [ "${path}" = "${path##*/}" ]; then
                        continue
                    fi
                    ;;
            esac
            dir=${path%%/*}
            if [ "${dir}" = "${path}" ] || [ ! -f "${repo_root}/${dir}/config.yaml" ]; then
                # A repository-level file, or a directory that is not an app.
                select_all=true
                break
            fi
            apps="${apps}${dir}"$'\n'
        done <<< "${changed}"
    fi
fi

if [ "${select_all}" = "true" ]; then
    build=$(jq -c '.build' "${matrix_file}")
    tests=$(jq -c '.test' "${matrix_file}")
else
    selected=$(printf '%s' "${apps}" | sort -u \
        | jq -R -s -c 'split("\n") | map(select(length > 0))')
    build=$(jq -c --argjson sel "${selected}" \
        '.build | map(select(.app as $a | $sel | index($a)))' "${matrix_file}")
    tests=$(jq -c --argjson sel "${selected}" \
        '.test | map(select(. as $a | $sel | index($a)))' "${matrix_file}")
fi

printf 'build=%s\n' "${build}"
printf 'test=%s\n' "${tests}"
