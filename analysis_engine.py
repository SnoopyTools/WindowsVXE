import re
from pathlib import Path

def index_project(root, mask):
    from bisect import bisect_right
    files={}; symbols=[]; resolved=root.resolve()
    declarations=re.compile(r'\b(struct|class|enum|protocol|actor|func)\s+(\w+)')
    view=re.compile(r':[^{}]*\bView\b')
    for p in sorted(root.rglob('*.swift')):
        try:
            if p.is_symlink() or not p.resolve().is_relative_to(resolved):continue
            s=p.read_text(encoding='utf-8')
        except (OSError,UnicodeError): continue
        m=mask(s); files[p]=(s,m)
        line_starts=[0]+[a.end() for a in re.finditer('\n',m)]
        matches=iter(declarations.finditer(m)); a=next(matches,None)
        while a is not None:
            following=next(matches,None)
            kind,name=a.groups()
            if kind in ('struct','class'):
                limit=following.start() if following else len(m)
                brace=m.find('{',a.end(),limit)
                if brace!=-1:limit=brace
                if view.search(m,a.end(),limit):kind='screen'
            symbols.append((kind,name,p,a.start(),bisect_right(line_starts,a.start())))
            a=following
    return files,symbols


def references(files,name):
    from bisect import bisect_right
    out=[]; pattern=re.compile(r'\b'+re.escape(name)+r'\b')
    for p,(s,m) in files.items():
        lines=s.split('\n'); starts=[0]+[a.end() for a in re.finditer('\n',m)]
        for a in pattern.finditer(m):
            line=bisect_right(starts,a.start())-1
            out.append((p,line+1,a.start(),lines[line].strip()))
    return out


from build_pipeline import correlate_template

WORKFLOW='''name: Visual Xcode Studio build
on:
  workflow_dispatch:
    inputs:
      project_path:
        description: Relative path to .xcodeproj, .xcworkspace or XcodeGen project.yml
        required: true
        type: string
      scheme:
        description: Shared Xcode scheme
        required: true
        type: string
      runner:
        description: GitHub hosted macOS image
        type: choice
        options: [macos-latest, macos-15, macos-26]
        default: macos-latest
      xcode:
        description: Installed Xcode version or default
        type: string
        default: default
      publish_release:
        description: Publish the IPA to GitHub Releases
        type: boolean
        default: true
permissions:
  contents: read
jobs:
  build:
    runs-on: ${{ inputs.runner }}
    timeout-minutes: 45
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - name: Generate Xcode project (XcodeGen)
        env:
          PROJECT_PATH: ${{ inputs.project_path }}
        run: |
          set -euo pipefail
          case "$PROJECT_PATH" in
            project.yml|*/project.yml|project.yaml|*/project.yaml) ;;
            *) echo "Not an XcodeGen spec; nothing to generate."; exit 0 ;;
          esac
          [[ "$PROJECT_PATH" != /* && "$PROJECT_PATH" != -* && "$PROJECT_PATH" != *..* ]] || exit 1
          command -v xcodegen >/dev/null 2>&1 || brew install xcodegen
          dir=$(dirname "$PROJECT_PATH")
          name=$(sed -n -E 's/^name:[[:space:]]*["'\\'']?([^"'\\''#]*[^"'\\''#[:space:]])["'\\'']?.*$/\\1/p' "$PROJECT_PATH" | head -n 1)
          [ -n "$name" ] || { echo "project.yml has no top-level name"; exit 1; }
          (cd "$dir" && xcodegen generate --spec "$(basename "$PROJECT_PATH")")
          generated="$dir/$name.xcodeproj"
          [ -d "$generated" ] || { echo "XcodeGen did not produce $generated"; exit 1; }
          echo "Generated $generated"
          echo "VXS_PROJECT=$generated" >> "$GITHUB_ENV"
      - name: Select Xcode and resolve packages
        env:
          XCODE_VERSION: ${{ inputs.xcode }}
          PROJECT_PATH: ${{ inputs.project_path }}
          SCHEME: ${{ inputs.scheme }}
        run: |
          set -euo pipefail
          if [ "$XCODE_VERSION" != default ] && [ -n "$XCODE_VERSION" ]; then
            [[ "$XCODE_VERSION" =~ ^[0-9]{1,2}(\\.[0-9]{1,2}){1,2}$ ]] || exit 1
            developer="/Applications/Xcode_$XCODE_VERSION.app/Contents/Developer"
            [ -d "$developer" ] || { echo "Requested Xcode is unavailable on this runner"; exit 1; }
            sudo xcode-select -s "$developer"
          fi
          xcodebuild -version
          PROJECT_PATH="${VXS_PROJECT:-$PROJECT_PATH}"
          case "$PROJECT_PATH" in
            *.xcworkspace) flag=-workspace ;;
            *.xcodeproj) flag=-project ;;
            *) exit 1 ;;
          esac
          [[ "$PROJECT_PATH" != /* && "$PROJECT_PATH" != -* && "$PROJECT_PATH" != *..* ]] || exit 1
          xcodebuild "$flag" "$PROJECT_PATH" -list -json > "$RUNNER_TEMP/project-discovery.json"
          xcodebuild "$flag" "$PROJECT_PATH" -scheme "$SCHEME" -resolvePackageDependencies 2>&1 | tee "$RUNNER_TEMP/package-resolution.log"
      - name: Build unsigned device app
        env:
          PROJECT_PATH: ${{ inputs.project_path }}
          SCHEME: ${{ inputs.scheme }}
        run: |
          set -euo pipefail
          PROJECT_PATH="${VXS_PROJECT:-$PROJECT_PATH}"
          case "$PROJECT_PATH" in
            *.xcworkspace) flag=-workspace ;;
            *.xcodeproj) flag=-project ;;
            *) echo "Expected Xcode project or workspace"; exit 1 ;;
          esac
          xcodebuild "$flag" "$PROJECT_PATH" -scheme "$SCHEME" -configuration Release -sdk iphoneos -destination 'generic/platform=iOS' -derivedDataPath "$RUNNER_TEMP/vxs-build" CODE_SIGNING_ALLOWED=NO build 2>&1 | tee "$RUNNER_TEMP/build.log"
      - name: Package unsigned IPA files
        run: |
          set -euo pipefail
          products="$RUNNER_TEMP/vxs-build/Build/Products/Release-iphoneos"
          mkdir -p "$RUNNER_TEMP/vxs-ipa"
          for app in "$products"/*.app; do
            [ -d "$app" ] || continue
            staging=$(mktemp -d)
            mkdir "$staging/Payload"
            ditto "$app" "$staging/Payload/$(basename "$app")"
            (cd "$staging" && ditto -c -k --keepParent Payload "$RUNNER_TEMP/vxs-ipa/$(basename "$app" .app)-unsigned.ipa")
            rm -rf "$staging"
          done
      - name: Upload unsigned IPA packages
        uses: actions/upload-artifact@v4
        with:
          name: unsigned-ipa
          path: ${{ runner.temp }}/vxs-ipa/*.ipa
          if-no-files-found: error
      - name: Upload build products
        uses: actions/upload-artifact@v4
        with:
          name: unsigned-ios-build
          path: ${{ runner.temp }}/vxs-build/Build/Products/Release-iphoneos/
      - name: Upload build log
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: build-log
          path: |
            ${{ runner.temp }}/build.log
            ${{ runner.temp }}/package-resolution.log
            ${{ runner.temp }}/project-discovery.json
          if-no-files-found: warn
  publish:
    needs: build
    if: ${{ inputs.publish_release }}
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      contents: write
    steps:
      - uses: actions/download-artifact@v4
        with:
          name: unsigned-ipa
          path: release-files
      - name: Publish to GitHub Releases
        env:
          GH_TOKEN: ${{ github.token }}
        run: |
          set -euo pipefail
          shopt -s nullglob
          ipas=(release-files/*.ipa)
          test "${#ipas[@]}" -gt 0
          gh release create "ipa-$GITHUB_RUN_NUMBER-$GITHUB_RUN_ATTEMPT" "${ipas[@]}" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --prerelease --title "Unsigned IPA (build $GITHUB_RUN_NUMBER)" --notes "Unsigned build from $GITHUB_SHA (run $GITHUB_RUN_ID). Not installable as-is: sign it or sideload with a signing tool such as LiveContainer, AltStore or Sideloadly."
'''

WORKFLOW=correlate_template(WORKFLOW)
