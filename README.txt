VISUAL XCODE STUDIO v1.0 RC3 — Windows (ChatGPT RC1 + Claude engine/interface merge)
Requires Python 3.10+ with Tkinter. Optional: Pillow (preview PNG export).
Extract into a new folder and run START.bat. Release builds: GitHub Actions
"Package Windows editor" builds, tests, installs/uninstalls, then publishes the
installer and portable ZIP to GitHub Releases.

WHAT RC3 ADDS (features brought over from SwiftUI Sim, rebuilt on this engine)
* Swift runtime for Run mode (swift_runtime.py): taps run your real code —
  view-model methods (ObservableObject, @Observable, @StateObject,
  @EnvironmentObject, @Environment(Model.self)), functions with arguments,
  closures passed in from parent views, structs (incl. mutating methods and
  editing array elements), enums (switch self, raw values, associated values,
  allCases), arrays/dictionaries/sets with filter/map/sorted/removeAll(where:)/
  firstIndex/…, if/guard/switch/for/while, UserDefaults (in memory), print().
  Previews now show real data from view models and computed properties.
  Network, files and other device-only APIs are reported, never guessed.
  Endless loops and runaway recursion are stopped.
* What ran panel: every tap lists all the Swift it executed — the action, each
  function it called (indented), closures from parent views, .onAppear/.task of
  screens it opened, state changes old → new, print() output, device-only code.
  "✎ edit" opens that code in the editor; older taps collapse (show ▸).
* Inspect only (Run toolbar): a tap shows what it would run without running it.
  Design mode shows the same for a selected button.
* State panel: every live @State / view-model value; double-click to change it.
* Console panel: print() output and warnings with File.swift:line links.
* Reset state (Run toolbar) starts the app fresh; .onAppear/.task run when a
  screen appears.
* Editing code while running keeps the app's state and current screen; pushed
  screens re-render from the edited code. The code the last tap ran is tinted in
  the editor.
* Design tab: edit the selected view's text, font size/weight, text and
  background colour (named or custom RGB), padding, width × height, corner
  radius, opacity and offset; ▲ Parent / ▼ Child selection. Drag a selected
  view on the phone to move it (.offset), Shift-drag to resize (.frame). Changes
  are written as ordinary SwiftUI modifiers in a sensible order, re-parsed before
  they are accepted, applied to the working copy and undoable.
* The renderer now draws .offset and Color(red:green:blue:).

WHAT RC2 ADDS TO RC1
* Real Swift parser (swift_lexer.py, swift_parser.py) with exact source
  offsets; 0 errors on 1,796 files from 13 real projects.
* iOS-accurate preview (view_tree.py, ios_render.py): navigation bars, toolbars,
  search, inset-grouped lists, tab bars, sheets, alerts, menus; follows computed
  properties, helper functions and your own custom views; loads localisations.
  Alerts/sheets/menus are no longer drawn inline as buttons.
* Run mode on the new engine: buttons change state, toggles/steppers/pickers/
  sliders/text fields, NavigationLink push + Back, sheets/alerts open and close,
  tabs switch, ForEach rows with per-row actions.
* Exact removal from the preview: click, right-click > Remove from screen,
  diff review, parser guard, goes through RC1's recoverable transaction/undo.
* New IDE interface (ui_theme.py, ui_shell.py, icons.py, app.ico): dark theme,
  icon toolbar, Design|Run switch, breadcrumb, file icons, line numbers,
  sectioned Inspector, status bar, welcome screen + recent projects, shortcuts
  (Help > Keyboard Shortcuts), high-DPI + dark title bar on Windows.
* Undo history persists between sessions; unsaved editor text is autosaved and
  offered back after a crash (session_persistence.py).
* Analyse > Unused Assets: finds unreferenced .xcassets sets (Swift literals via
  the lexer, runtime-built names, generated asset symbols, storyboards, plists,
  project file), removes them outside the working copy, restorable.
* Signed IPA for apps with extensions (resign_ipa.py embedded in the v3 signed
  workflow; see SIGNING.txt).
* Feature-removal planning ~20x faster on large projects (same results).
* Legacy preview still available: untick "iOS renderer".

PREVIOUS NOTES
VISUAL XCODE STUDIO v0.85 RC — Windows prototype
Requires Python 3.10+ with Tkinter. No pip packages required.
Extract into a new folder and run START.bat.

Open demo, Swift file, source folder or ZIP. All edits are made in a temporary
working copy. Export ZIP before closing; original source is not modified.
Project analysis lists Swift View declarations (screen candidates), functions,
types and identifier matches. Filter by name/kind/path; double-click a row
or reference to jump to the source. Reopen the analysis after edits.
Preview remains approximate and does not execute Swift or Apple frameworks.
Removing a visual element removes its expression only; shared code is not
automatically removed. Review and compile all changes. Lexical references
are not compiler-resolved and do not prove that code is unused.

REMOTE BUILD (first implementation)
1. Open a real Xcode project folder or ZIP (demo is only a Swift source example).
2. Click GitHub build setup. It adds .github/workflows/visual-xcode-build.yml
   to the working copy. Export ZIP and extract it.
3. Push the exported contents to your GitHub repository, ensuring .github
   is at the repository root (not inside an extra wrapper folder).
4. On GitHub, Actions > Visual Xcode Studio build > Run workflow. Enter the
   repository-relative path to the .xcodeproj or .xcworkspace and shared scheme.
   The workflow must be on the default branch for manual dispatch.
5. Download unsigned-ios-build and build-log from the workflow run artifacts.
   The build uses a GitHub-hosted macOS runner and requires available minutes,
   accessible dependencies and a working shared scheme. The unsigned app is
   not a signed installable IPA. Signing, direct push, dispatch and monitoring
   from the Windows UI are future features.

Tested: Python syntax, demo index/reference lookup, Tk GUI launch and source
navigation under Linux/Xvfb. Not tested on Windows or a live GitHub macOS runner.

v0.4: Nested stack preview, mouse-wheel scrolling, screen navigator, property modifier insertion and control insertion. Double-click a preview element or use Open screen to choose a detected view. Screen navigation opens the source file, not a running app. Property changes append modifiers rather than replacing existing ones; the preview does not accurately reflect them yet. Control insertion accepts SwiftUI source expressions. Layout is approximate; no drag and drop, runtime state or compiler validation. Existing GitHub workflow setup remains available. Tested Python compilation, nested horizontal layout and Linux Tk GUI smoke test, not Windows or remote compilation.

v0.5: Design / Run preview / Back controls above preview. Run mode follows
unambiguous literal NavigationLink destinations. Demo Open IPA uses a native
file picker and reads ZIP directory metadata only; demo Settings opens a
simulated settings screen. Toggle, text entry and slider values are local
preview state, not Swift bindings. Arbitrary imported button actions show the
recognised calls and an unsupported-action message, never execute Swift.
Dynamic navigation, sheets, alerts and tab behaviour remain unsupported.
Linux Tk GUI smoke tested; Windows and remote Xcode build not tested.

v0.6 additions
- Design screen navigator scopes the preview to the chosen View declaration.
- Run preview starts at the first View in the selected source file.
- Simulates simple Button assignments (show = true) connected to a
  .sheet(isPresented: $show) or .fullScreenCover with a direct View destination.
  This is pattern matching, not actual execution; conditions are not evaluated.
- Review feature dependencies: select a UI element in Design mode and click
  the new review button. Inspect matching declarations and source references.
  Outside matches includes declaration occurrences. No claim of unused code.
  Remove UI only preserves declarations; Undo deletion restores the expression.
- No new dependencies; existing GitHub workflow generation retained.
- Known limits: dynamic navigation, arbitrary Swift, exact rendering, semantic
  dependency resolution and direct GitHub operations remain unsupported.
- Tests: python test_v06.py. Linux Tk GUI smoke test exercised demo navigation,
  dependency dialog and imported single-file sheet navigation. Windows untested.

v0.7 additions
- Preview now approximates literal foreground/background colours, font sizes,
  leaf padding and fixed leaf height. Dynamic expressions, inherited modifiers,
  precise Apple layout and arbitrary Swift execution are not supported.
- Edit visual properties can append a background colour; preview reflects
  supported literal styles. Removal opens feature review with a source diff.
  Declarations are still preserved; compiler validation is required.
- GitHub Actions panel uses separately installed GitHub CLI (https://cli.github.com/).
  Run gh auth login in a terminal, generate the workflow, export and push the
  project to your repository (workflow must be present on the default branch).
  Enter owner/name, branch, project/workspace path and shared scheme, then
  Start build. List runs gives IDs; use an ID to view logs/download artifacts.
  No automatic upload or signing. Builds may consume billed Actions minutes.
- Tests: python -m unittest -v. Linux GUI smoke tested; Windows and live GitHub
  dispatch/download not tested.

v0.8 — GitHub snapshot publishing and build diagnostics
Install Git for Windows and GitHub CLI, run gh auth login and gh auth setup-git.
Use GitHub build setup, then GitHub Actions > enter owner/name > Publish snapshot.
Review the file list and confirm. The app publishes an independent snapshot commit
on a NEW visual-xcode/timestamp branch in an existing repository. It refuses an
existing branch; it does not merge changes or update the default branch. The
remote must permit pushes. To dispatch, the workflow must already exist on the
repository default branch (install it there manually once), and on the snapshot
branch. Set the project/workspace path and shared scheme, then Start build.
View log and Build diagnostics parse common Xcode compiler errors and warnings;
double-click a diagnostic to jump to a uniquely matching local filename. The
local file may have changed since the build, so verify the line before editing.
Review all uploads for secrets and licenses. Filename exclusions are not a full
secret scan. Excluded files may be needed for some projects. Builds are unsigned.
Tested with a local bare Git repository, not live GitHub or Windows.

v0.9: Navigation map (inferred static links), drag between sibling controls in Design mode, up/down and Duplicate buttons, Undo edit. Reordering is restricted to plain standalone expressions in one supported layout closure; conditional or unsupported layouts are refused. Navigation map is lexical and may miss dynamic links. No native Swift execution or automatic declaration removal. Windows and live remote compilation not tested.

V0.10: Unused function review scans simple private functions for single raw source matches. Select candidates, inspect diff, then apply. Undo edit restores the reviewed multi-file transaction if unchanged. Not compiler-resolved; build/test after removal. No automatic file deletion or signing.

v0.11: Swift source syntax highlighting and improved lexical masking for nested comments and raw strings. Still not a complete Swift grammar (interpolation and regex literals are not fully parsed). Build status button queries a selected GitHub run. Regenerate GitHub build setup to add unsigned IPA packaging to the workflow; install the updated workflow on the default branch and the build branch. Unsigned IPA files are build artifacts, not installable signed apps. No automatic signing or live remote build validation is included.

v0.12: Static TabView preview switching and GitHub Watch build.
Open Demo/TabsView.swift, enter Run preview and click a tab beneath the content.
TabView supports directly detected child views only, not dynamic ForEach tabs,
selection bindings, or arbitrary Swift code. Tab labels may also appear in the
lexical layout. Watch build uses gh run watch, waits up to 30 minutes and displays
output when the command finishes; it does not stream logs or trigger a build.

=== v0.13 release candidate ===
Run START.bat on Windows with Python 3.10+ and Tkinter. Existing v0.12 features are retained.
New: GitHub panel fills project/workspace and shared scheme if exactly one is found; preview shows PNG/GIF assets in uniquely matched .imageset catalogs; ZIP import rejects traversal, symlinks, duplicate names and oversized archives; folder import skips symlinks.
GitHub build setup writes device-build and simulator-screenshot workflows. Install both on the repository default branch, then publish a reviewed snapshot and use GitHub Actions > Simulator screenshot (select branch, project and shared scheme). List runs, enter run ID, watch and download artifacts. Open app-screenshot.png from simulator-preview on Windows to compare with the approximation. This is a proposed remote real-runtime screenshot workflow, not a live simulator; needs macOS/GitHub verification. It selects an available iPhone and expects exactly one simulator app product. The demo contains source snippets, not a compilable Xcode project.
Create draft GitHub release from IPA: choose an existing Git tag on the intended commit and a local IPA; explicitly confirm upload. It creates a draft, not a public release. Signing status is unverified. Publish the draft on GitHub only after review. GitHub CLI and Git must be installed/authenticated; usage may incur charges. Workflows execute repository code remotely, so only build trusted projects.
Known limits: local preview is lexical and approximate, not Swift execution. No compiler-resolved dependency analysis, full UIKit support, arbitrary SwiftUI rendering, or integrated code signing. Device IPAs are unsigned. Windows, live GitHub and macOS workflow operation are not verified in this release. Do not consider this a finished v1.0.
Tests: python -m unittest discover -v (26 passed in Linux), python -m compileall -q . (passed); Tkinter GUI smoke test under Xvfb passed for demo, preview mode and GitHub panel.

v0.14 RC
- Expanded custom views: separate read-only approximation of unambiguous zero-argument custom SwiftUI views across project files. Does not execute Swift, resolve parameters, bindings, or conditionals. Use normal Design mode to edit original source.
- Open simulator screenshot: view PNG downloaded from the GitHub simulator workflow, scaled to fit. This is a static screenshot, not live simulation.
- Existing workflows and editing tools retained. Windows and remote macOS execution not verified for this release.


v0.15 RC: UIKit storyboard inspector (static saved frames), scene selector, nested controls, action/segue references, literal label/text field/text view editing with undo. Auto Layout and runtime UIKit are not executed.

v0.16 RC: UIKit saved-frame editing and reviewed nested-control removal. XML references to removed IDs block deletion (including constraints and outlets); Swift references and runtime behavior are not resolved. Structural changes reserialize XML, so formatting may change. Review diff before applying. Saved frames may be overridden by Auto Layout. Undo edit restores the working copy. Windows and remote builds not tested.

v0.17 RC — optional compiler syntax inspector
Open a Swift file and click Compiler syntax tree. Install the official Swift Windows toolchain from https://www.swift.org/install/ if swiftc is not on PATH. Restart Studio after installing. Existing features do not require Swift. The inspector parses a temporary copy of the current editor contents using swiftc -frontend -dump-parse. It displays a structured tree, raw compiler output and syntax diagnostics, without executing or building the app. Double-click located nodes to jump to their lines. This is syntax-only, not type checking or reference resolution. The compiler dump format may vary between toolchain versions. The existing visual renderer and removal engine still use their prior lexical analysis.

v0.18 RC — optional syntax guard
Enable Validate edits in the preview toolbar after installing swiftc. Visual edits (including removal, duplication, reordering and property changes) and reviewed multi-file private-function removals are parsed before committing. Newly introduced syntax errors block the edit. If the original also fails to parse or the compiler is unavailable, an explicit override prompt is shown. Disabled by default; manual source edits are not guarded. Validation is synchronous and may take time on large edits. Syntax checks do not resolve types, references or runtime behavior. Always compile and test the exported project. Linux automated tests: 44 passed; Windows and GitHub not verified.

v0.19 RC: select a SwiftUI control, open Review feature dependencies, then
Review UI + newly unused private functions. Review the combined diff before
applying. Only simple private functions newly unreferenced by the selected
removal or its cascade are proposed; pre-existing unused functions are left
alone. Raw identifier matches can conservatively prevent removal. This is not
semantic analysis and cannot guarantee runtime safety. Undo edit restores the
whole transaction. Optional Swift syntax validation is retained. Build and test
before deployment. 47 automated tests passed locally; Windows GUI and live
remote compilation have not been tested in this release.

v0.20 RC: Unused screen review lists simple private top-level SwiftUI structs with no other raw name matches in indexed Swift files. Review the diff, apply and undo using the existing multi-file system. Source files are retained, even if emptied. This is lexical evidence only; runtime references, other languages and unreadable files are not resolved. Build and test after removal. Both unused declaration review modes recheck the full Swift index before applying.

v0.21 RC — Shared simulated SwiftUI state
Run Preview now shares simple $name bindings within the current screen, reads literal @State defaults, respects read-only .constant bindings and supports literal slider ranges. SecureField values are masked in the preview. No Swift code is executed. Complex expressions, observable objects, computed bindings and conditional rendering are not supported. Windows GUI and live GitHub compilation have not been tested in this release. Run python -m unittest discover to execute the regression suite (55 tests passed in the development environment).

v0.22 RC — Conditional preview
Run Preview filters UI nodes in simple if flag / if !flag / if true / if false blocks and optional else blocks using the current simulated Boolean state. Open Demo, select ConditionalView.swift, and switch to Run Preview. Click Enable analysis to switch branches. Design mode keeps both branches editable. Unknown conditions remain visible; else-if chains, compound expressions and general Swift execution are unsupported. This is lexical simulation, not compiler-resolved control flow. 61 automated tests passed locally; Windows GUI and remote compilation remain unverified.

v0.23 RC: Run Preview supports simple literal Button("label") closures that mutate declared local @State values via assignment, toggle(), or numeric += / -=. Unsupported mixed actions are not partially executed. This is a simulation, not Swift execution. Open Demo/ButtonStateView.swift and enter Run Preview to test shared state and conditional visibility. Buttons with modifiers or additional closures are not handled by this interpreter.

v0.24 RC — Static ForEach preview
Run Preview expands bounded literal integer ranges and homogeneous literal string/integer arrays with id: \.self when the closure consists of a single Text call. Supports Text(item), Text(String(item)), and simple string interpolation. Generated rows are read-only, while Design mode retains the original source nodes. Up to 50 rows per loop; dynamic collections, complex row layouts, mutable lists and arbitrary Swift execution are not supported. Try Demo/ListPreviewView.swift in Run Preview. 73 regression tests passed; Windows GUI and live GitHub compilation are unverified.

v0.26 RC — Approximate UIKit Auto Layout
In UIKit storyboard inspector, select a device size and enable Approximate Auto Layout. Supported required equality constraints between siblings or their parent are solved in local coordinates. Underdetermined layouts retain saved values for free variables; unsupported or contradictory constraint groups retain saved frames and report warnings. This does not model safe areas, intrinsic content size, priorities, inequalities or UIKit runtime. Preview only; frame edits still use original saved coordinates. 77 regression tests passed under Linux; Windows GUI not tested.

v0.27 RC — Compiler-resolved references (read-only)
Click Compiler-resolved references in the right panel, select files belonging to one Swift module, then Analyse selected files. Requires swiftc on PATH. The compiler type-checks temporary copies, one primary file per invocation, with a 90-second total timeout and 100-file limit. References with explicit source and declaration locations in the selected files are shown; double-click to jump to use or select Go to declaration. Results are withheld on any compiler error. The inspector distinguishes same-named methods by their resolved declaration. It does not use the Xcode project build settings or iOS SDK, so SwiftUI/UIKit imports generally cannot be resolved on Windows. It is not an exhaustive reference index; never infer unused code from missing results. Existing removal logic remains lexical. Compiler AST output is version-dependent. Windows GUI and GitHub builds not tested. 80 regression tests passed under Linux.

REMOTE APPLE SDK SEMANTIC INDEX (v0.28)
Run GitHub build setup, publish the workflows and helper on the default branch,
then publish a snapshot branch including both. In GitHub Actions select the
project/workspace and scheme, then Build remote semantic index. Download the
semantic-index artifact and open semantic-index.json using Open remote semantic
index in the editor. Filter by symbol; Show same symbol groups by compiler USR.
Double-click to jump only if file bytes still match the compiled snapshot.
The index covers only the chosen scheme/build configuration and indexed source.
It is read-only and cannot prove a symbol is unused. No automatic deletion.
The exporter was tested with Swift/libIndexStore on Linux; Xcode runner paths
and actual workflow execution remain unverified.

v0.29 RC: Compiler-index checked feature removal. Import a project and generate
its semantic index with the GitHub Xcode workflow. Before changing source,
select a control in Design mode, choose Review feature dependencies, then
Compiler-index checked feature removal and select semantic-index.json.
Review the diff and apply. The check is repeated immediately before applying.
The existing lexical planner is still used; the compiler index is a separate
conservative gate, not a semantic refactoring engine. Missing source coverage,
stale hashes and surviving indexed occurrences of deleted declarations block
changes. Only deletion diffs are supported; repeated text can make diff
alignment ambiguous. Index coverage is limited to the compiled scheme and
configuration; dynamic references and other targets may be absent. Always
compile and test after editing. Undo restores the affected files. Rebuild the
index after edits. Windows, live GitHub builds, signed IPA generation and live
remote simulation have not been verified. A remote Mac with a genuine simulator
is required for native interactive execution; GitHub screenshot jobs are not
an interactive simulator.

 v0.30: Remote Mac simulator panel; see REMOTE_MAC.txt. External VNC viewer, not embedded.

v0.31 RC: reorganised IDE workspace with grouped menus, Files/Screens browser,
filterable screen list, Ctrl+P quick file search, Ctrl+S save, resizable preview/source
panes, source filename indicator, scrollbars, and separate Inspector/Analysis tabs.
Screen discovery is lexical; refresh after structural edits. Windows and live remote
services remain unverified. Existing editing and build engines are unchanged.

v0.32 RC: Build, monitor and retrieve artifacts in one operation (GitHub Actions panel).
Regenerate workflows using GitHub build setup and install updated workflows on the
repository default branch and the intended build branch. Publish the project first.
The integrated command uses a unique request ID to select the exact run, polls its
status, retrieves logs and downloads artifacts only on success. Output uses a new
run-ID directory. Remote builds may continue if monitoring times out or closes.
Live GitHub and Windows testing still required. Signed builds require existing
signing environment configuration described in SIGNING.txt.

v0.33 RC: approximate layout now handles literal stack spacing and alignment,
fixed widths, container padding, inherited font sizing, Group, LazyVStack,
LazyHStack, Spacer minimum lengths and Divider. This is not Apple's layout
engine: flexible space distribution, intrinsic sizes and dynamic modifiers
remain unsupported. Existing 95 tests plus four new layout tests passed.
Windows and remote Mac builds were not tested for this release.

v0.34: Visual properties now show current direct modifier arguments and replace
supported literal modifiers in place, preserving order and nested child styles.
Remove checkboxes delete supported modifiers; frame entry accepts width,height
and retains an existing dimension if its entry is blank. Complex, repeated or
closure-based modifiers are rejected for manual review. 106 regression tests
passed under Linux; Windows GUI and remote builds have not been tested.

v0.35: View > Expanded custom views now identifies original source locations.
Click a rendered element to see its file and line; double-click to return to
Design mode and select the original control when its source position matches.
Synthetic component wrappers open the component definition. Shared definitions
are edited globally, not per instance. Reopen the expanded preview after edits.
Only unambiguous zero-argument custom views are expanded; no Swift execution.

v0.36 RC — Navigation editing and Windows packaging
In Design mode select a NavigationLink, then Navigate > Retarget selected link.
Choose an unambiguous screen with a zero-argument initializer, review the source
change, and apply. Undo restores the source. Static links with literal labels
only; compiler validation checks syntax, not initializer availability.

Windows packaging: install Python and PyInstaller 6.11.1, then run
BUILD_WINDOWS.bat. Keep the entire dist/VisualXcodeStudio folder together;
launch VisualXcodeStudio.exe. Alternatively upload the contents of this folder
(including .github) to a repository and dispatch Package Windows editor.
The workflow uploads the standalone directory as an artifact. The packaged
editor still requires Git, gh, Swift and/or SSH for features that use them.
The Windows build has not been executed in the development environment.

v0.37 — Component Preview milestone (development build, not v1.0)
==================================================================
Use View > Expanded custom views. Open Demo/ComponentPreviewView.swift
and select ComponentPreviewView in the screen navigator for the demo.
The expanded preview now resolves simple memberwise arguments for custom
views, literal defaults, nested argument forwarding and basic @Binding
initial values from literal @State or .constant calls. It draws supported
literal styles and shows initial Toggle state. Source navigation continues
to target original definitions in the working copy, not generated text.
Expansion is read-only and never writes substituted values to Swift files.
Unsupported argument expressions remain unexpanded. This is not a Swift
interpreter: live two-way bindings, arbitrary initializers, closures,
observables, dynamic collections and exact SwiftUI layouts are not supported
by this expanded preview. State lookup and name resolution are heuristic.
Select a screen before expanding to avoid rendering all view declarations
in the same file. The primary Design/Run preview is unchanged.

Windows installer: the existing Windows packaging workflow also builds a
per-user Inno Setup installer and uploads it as a separate artifact. It
requires Inno Setup 6 installed on the Windows runner. Locally run
BUILD_WINDOWS.bat then compile installer.iss with Inno Setup 6. Neither the
Windows executable nor installer was built or verified in this Linux session.

Verification in Linux: original baseline 113 pytest tests passed; updated
124 pytest tests passed (plus 6 subtests), 124 unittest tests passed, Python
compileall passed. A headless Tk desktop smoke test opened the real editor,
imported the new demo and verified both rendered cards and On/Off labels.
No live macOS build, signing, device installation or simulator session was
performed. No original imported source or uploaded ZIP was modified.

v0.38 Interactive Components
Enable Expanded components in the main canvas toolbar. Choose a specific view from Screens, then Run preview (or select the screen again after switching modes). Supported memberwise custom components can share literal caller @State through @Binding, including nested forwarding, toggles, text fields and sliders. Simple Boolean conditions and allowlisted button state mutations are simulated; constant bindings remain read-only. In Design, click an expanded control to locate its source definition (edits affect all instances). Disable the checkbox to return to the original design/run canvas and drag-and-drop editing. The expanded mode does not yet reproduce dynamic lists, arbitrary Swift, child-local state, or native SwiftUI rendering. No source is changed by simulated interactions. Windows installer, remote Xcode and signing remain unverified.

v0.39 — Component and Constraint Editing
- Expanded Run mode supports separate literal @State values per expanded child instance, including forwarding child bindings to nested custom components. Component-local simulation is reset when expanded source changes; arbitrary Swift is not executed.
- Supported bounded static ForEach rows now render in expanded Run mode, including within supported conditional branches. Generated rows are not editable source elements.
- UIKit storyboard inspector: select a control, choose Edit constraints, review the constant/priority change and apply to the working copy. Undo uses existing project history. Solver now recognizes implicit firstItem dimension constraints and leading/trailing as left-to-right approximations. Optional priorities and unsupported constraints still retain saved frames rather than pretending to solve native UIKit.
- Run python gui_smoke.py on a desktop, or xvfb-run -a python gui_smoke.py on Linux. Windows packaging CI now includes this smoke test before building.
- See VALIDATION_v039.txt for verified results and outstanding platform requirements.

v0.40 — Strict compiler validation
Feature-removal and unused-function/screen review dialogs now offer a strict Swift typecheck before applying. Both baseline and proposed source are checked in temporary directories, and only successful checks enable the strict apply button. Existing lexical and compiler-index workflows remain available. A successful local check is not an Xcode build: projects requiring Apple SDKs, dependencies or multiple targets may not be checkable locally. No project code is executed by this check. The existing confirmation and stale-project checks still apply.

v0.41 Build Diagnostics
Integrated GitHub builds now retrieve diagnostic artifacts even after failed runs.
Each run folder contains build-result.json with remote status, request ID,
artifact retrieval errors, file sizes and SHA-256 digests. The integrated UI
reports success only when the remote run succeeds and the expected output
passes basic structural checks. IPA ZIP integrity and app plist entry presence,
PNG signature or semantic index JSON shape are checked; this is not a signature,
installability, image decoding or semantic correctness verification. Existing
manual download and publishing paths remain unchanged.

v0.42 — Remote native simulator discovery and screenshot viewer. See REMOTE_MAC.txt.

v0.43 — Windows-safe archive import, transactional working-copy staging and temporary extraction cleanup. Archive entries using ambiguous Windows paths are rejected rather than silently renamed.

v0.44 — Interactive expression preview milestone. Run mode (standard and expanded) supports bounded arithmetic (+, -, *), comparisons, Boolean combinations, state-backed Text labels and basic string interpolation. Button assignments can use supported state expressions; updates remain atomic. Unsupported expressions are not executed. Numeric types remain approximate, division/remainder, function calls, else-if chains and arbitrary Swift execution are unsupported. No native Apple SDK, Windows installer or signed IPA was tested for this release.

v0.45 Dynamic Content
Run Preview now supports ordered if/else-if/else chains and bounded state-dependent
ForEach integer ranges containing a single Text row, including calculated interpolation.
Both standard and expanded preview paths receive virtual state lookup. Unsupported
conditions remain approximations; generated rows are not directly source-editable.
Maximum 50 rows per range. No imported Swift code is executed. Windows packaging,
Apple SDK builds and remote simulator integration were not tested in this release.

v0.46 Nested Dynamic Layouts: bounded read-only ForEach rows with HStack, VStack, ZStack, Group, Text, Image, Spacer and Divider; calculated text uses the row's own variable. Original source is unchanged. Interactive controls, nested loops and conditional row bodies are not expanded. The preview remains an approximation, not Apple's renderer. Up to 50 rows per loop, with a 2,000-node budget for complex expansion.

 v0.47 Interactive Dynamic Rows: standard Run preview supports literal-labelled buttons in generated nested rows, with read-only row variables and atomic local @State updates. Expanded component mode remains read-only for generated rows. No Swift execution.

 v0.48 Expanded Row Interaction: generated buttons now work in expanded component previews, including independent component state and single-button rows. Child actions retain binding restrictions.

 v0.49 Conditional Rows: supported ForEach row bodies evaluate if/else chains using row-local values and preview state. Nested loops remain unsupported; unknown predicates retain approximate branches.

v0.50 Nested Loop Preview
Nested ForEach ranges can reference outer row variables. Generated button actions carry both inner and outer local bindings, including in expanded custom components. Nested conditions are evaluated in their own row scope. Limits: 50 values per loop, bounded recursion and expansion work; unsupported constructs may fall back to approximate static previews. Native Swift execution is not provided. Windows packaging and Apple SDK validation remain unverified.

v0.51 UIKit Constraints and Navigation Safety
UIKit storyboard inspector supports reviewed edits to relation and multiplier alongside constant and priority. Positive decimal and ratio multipliers are accepted for two-item constraints. Required equality previews respond to changed multipliers; inequality and non-required groups still retain saved frames with warnings. Static NavigationLink preview now requires a literal label and unambiguous direct zero-argument destination; argument-based and dynamic destinations are deliberately rejected rather than guessed. Native Apple SDK and Windows installer testing remain outstanding.

v0.52 UIKit Constraint Creation and Removal
The storyboard inspector can add required fixed width/height or parent/sibling equality constraints and remove existing constraints through the working-copy diff review. Creation disables autoresizing-mask translation for the selected control. External references block deletion. XML serialization may change formatting; Apple Interface Builder compilation is not verified. The static solver remains equality-only.

v0.53 UIKit Inequality Layout
Required equalities and inequalities now share a bounded static solver. Free
coordinates start from saved frames; projections enforce bounds without changing
required equalities. Conflicting or unresolved groups retain saved frames.
Optional priorities, layout guides and native UIKit intrinsic sizing remain unsupported.

v0.54 — UIKit priorities and navigation
----------------------------------------
In the UIKit storyboard inspector, enable Approximate Auto Layout to use required constraints first and then try optional constraints in descending priority. Conflicting optional constraints are skipped and identified in the diagnostics. Equal priorities are attempted in source traversal order, not UIKit's runtime optimization. Required conflicts still retain saved frames. The solver is a conservative approximation and may reject a feasible inequality system if iteration does not converge.
For root safe-area guide constraints, enter explicit top, left, bottom, right insets (points) and press Apply insets. Blank means unknown; no device-specific values are assumed. Nested guides and intrinsic content sizes remain unsupported.
Select a control with one supported local segue and press Follow selected segue. Navigation controller root relationships are resolved; Back in preview returns to the previous scene. Multiple destinations, unsupported segue types, missing destinations and cycles are refused. This does not execute UIKit or action methods, and does not implement a full navigation stack.
No new runtime dependencies. Existing source review and working-copy safeguards are unchanged.
Validation: see VALIDATION_v054.txt. Run python -m pytest -q and each gui_*smoke.py plus gui_smoke.py under a graphical session. Native Windows and Apple SDK validation remain pending.

v0.55 — Intrinsic layout preview and nested constraint isolation
Enable Approximate Auto Layout and Estimate intrinsic sizes in the UIKit inspector.
Single-line labels, buttons, text fields, switches and activity indicators receive estimated
sizes, with hugging and compression-resistance inequalities at their XML priorities.
This opt-in preview never changes the storyboard. Font metrics are approximate; multiline
labels and unsupported controls retain their existing sizing behavior. Nested groups no
longer incorrectly treat descendant-local constraints as parent-group constraints.

v0.56 — Cross-hierarchy constraint preview
Automatically uses a whole-tree solver for cross-hierarchy references and
explicit layout margins. Local frames remain local; ancestor offsets are
included in equations. Unsupported guides and conflicts retain saved frames.
Left-to-right directional margins only; nested safe-area propagation and
Apple SDK fidelity are not implemented. See VALIDATION_v056.txt.

v0.57 — Static UIKit navigation choices
Follow selected segue opens a destination chooser for multiple local destinations or tab relationships. Back in preview returns to the previous scene; manual scene selection resets history. Static preview only, not UIKit runtime execution.

v0.58 — Priority tiers and nested safe areas
- Tied optional constraints are first attempted together. If incompatible, the preview approximates a minimum maximum error envelope and retains that envelope for lower priorities. A secondary greedy exact-preference pass can still depend on ordering. Single incompatible optional constraints retain previous skip behavior.
- Nested safe-area guides approximate clipping against the root safe rectangle, using iterative branch selection and verification. Non-convergence or infeasible branches retain saved frames. Actual UIKit safe-area propagation (including controller-specific insets) is not reproduced.
- Invalid root insets exceeding device dimensions are rejected. No source XML changes or new runtime dependencies.

v0.60 — UIKit layout and navigation preview milestone
Consolidates the v0.54–v0.58 static UIKit improvements. Constraint multiplier validation is shared by both solvers; Interface Builder placeholder constraints no longer disable a layout; feasible nonnegative dimensions can be recovered without explicit inequality constraints. Initial navigation containers open their first resolvable destination, and compact/landscape device sizes are available. Demo/UIKitAccount.storyboard is a synthetic preview fixture, not an Xcode-validated app. See VALIDATION_v060.txt for scope and limitations.

v0.61 — Paired Apple SDK validation groundwork
From Design mode select a UI element, open Review feature dependencies, then review UI + newly unused private functions (or compiler-index checked feature removal). Review the diff. The Paired Apple SDK builds then apply button exports a ZIP with baseline and proposed project snapshots, hash manifest, helper and workflow. Choose the relative project/workspace and shared scheme. Extract into a separate private GitHub repository or branch containing only this bundle and push the contents; use Actions > Paired Apple SDK validation > Run workflow. Review both logs and download the paired-validation artifact. In the still-open Studio review import validation-receipt.json from your trusted run. Both builds must report passed and the working copy, proposed edits and build settings must still match the original manifest. Confirm and apply; project-wide Undo remains available. The legacy apply option remains available and is not SDK validated.
Never run untrusted project build scripts. The workflow requests no signing secrets and read-only repository permissions. Inspect the exported contents before uploading: the extension denylist cannot detect arbitrary embedded secrets. The bundle stores file contents, not executable mode metadata or empty directories; dependencies, Git metadata, symlinks, and Git LFS filters may require additional handling. Git checkout byte changes cause validation to fail closed. The receipt is not authenticated by Studio: it must come from a trusted run. No claim of exhaustive SDK, runtime, Release, device or all-target coverage; builds only one Debug simulator scheme. No actual GitHub/macOS run performed during development. Resource guard blocks possible references to proposed cascade functions in storyboard/XIB/plist and Objective-C/C-family source; lexical matches may be false positives and dynamic references can be missed. Binary/non-UTF-8 resources block cascade conservatively.

v0.62 — GitHub receipt verification
After exporting and running the paired validation bundle in a trusted private repository, enter the repository, completed run ID and reviewed full commit SHA in the paired validation dialog. The authenticated gh CLI fetches run metadata and the named artifact, checks workflow path, repository, commit, successful completion and run attempt, then verifies the exact local snapshot manifest again before applying. Re-export older bundles to include run attempt metadata. Manual receipt import remains explicitly trust-based. This does not attest workflow contents or protect against malicious build scripts; review the commit and use an isolated repository without secrets. No real GitHub run or native Windows execution was performed in this release.

v0.63 — Indexed dependency protection
The semantic removal gate rejects partial deletion of indexed symbol occurrences,
including Unicode identifiers, and checks removed indexed declaration names against
non-Swift resources. Empty compiler index identities are rejected. USR matching
continues to distinguish overloads. These conservative checks can reject valid edits;
index coverage does not establish runtime reachability or Apple SDK correctness.

v0.64 — Multi-file feature removal
Analyse > Multi-file feature removal: select a current compiler index JSON, add inclusive Swift line ranges across files, and review the unified diff. The planner rejects overlapping/invalid ranges, stale indexes and surviving indexed references. The new route requires the paired Apple validation receipt before applying, and records one multi-file undo entry. Existing edit routes remain unchanged. This is explicit range selection, not automatic feature discovery. Index coverage, runtime behavior and trusted receipt provenance remain limitations. Real macOS and Windows execution are not verified.

v0.65 — Indexed feature discovery
In Multi-file feature removal, select proposed source ranges and click Discover indexed feature impact. The read-only table groups compiler occurrences by USR and identifies surviving occurrences, potential orphan declarations, shared dependencies and external/unindexed declarations. Double-click a result to locate the line; manually select full declaration ranges before reviewing the diff. Discovery never removes code and does not bypass paired Apple validation. Missing/stale indexed files block discovery. Index completeness across targets and runtime reachability are not established; potential orphans are suggestions only.

v0.66 — Recursive feature suggestions
In Multi-file feature removal, select initial ranges then choose Suggest recursive private-function ranges. Review the displayed candidate bodies and optionally add them to the existing selection. The normal diff, dependency checks and mandatory paired Apple builds still apply. Only simple private functions with conservative lexical boundaries are suggested; attributes, directives, slash-containing bodies and ambiguous boundaries are excluded. This is not a Swift parser or runtime reachability proof. Compiler index fixtures are synthetic.

v0.67 — Indexed screen discovery
The Multi-file feature removal window now includes Suggest private screens and functions. This opt-in mode expands recursive suggestions to simple top-level private SwiftUI View structs and UIKit controller classes with single-line inheritance declarations. Each suggested screen must pass the existing deletion planner, including member USR and non-Swift resource checks. Ambiguous syntax, comments/slashes, directives, escaped or multiline strings, prior attributes, nested declarations and shared references are conservatively excluded. Review the suggested source, add ranges, inspect the diff and perform mandatory paired Apple validation. No code is changed by discovery. Actual SDK compilation and runtime safety are not established by these synthetic fixtures.

v0.68 — Transaction safety
Reviewed multi-file edits and multi-file undo now stage replacements and original-byte backups before writing. Each replacement is atomic; on failure completed writes are rolled back using original bytes, with recovery paths reported if rollback fails. Symlink paths are rejected and hard-linked originals are not modified in place. This is not crash-atomic across files; ordinary undo restores text, not necessarily original line endings. External concurrent writes cannot be fully excluded. Native Windows and Apple SDK execution remain unverified.

v0.69 — Resource dependency protection
Expanded the shared removal guard to inspect binary property lists, BOM-marked UTF-16 resources, XML-decoded attributes and text, OpenStep Unicode escapes, localized strings, Xcode project and scheme metadata, and Core Data model contents. Linked resource directories and malformed XML block removal. Generic JSON is intentionally excluded because compiler index JSON can itself contain the removed symbol names. This is conservative name matching, not proof of runtime reachability; resources are never automatically deleted. Live Apple SDK and Windows verification remain outstanding.

v0.70 RC — Integrated feature removal
The batch GUI smoke test now exercises the real review, bundle export, failed
receipt rejection, successful receipt application and project-wide undo using
synthetic fixtures. Paired builds reject persistent snapshot mutations detected
after xcodebuild returns, and snapshot preparation rejects aliased edit paths.
Builds generating tracked source or resources may fail this conservative check.
This cannot detect transient modifications restored before the check, changes in
excluded directories, malicious workflows, or runtime dependencies. Manual
receipt import remains trust-based. Automatic resource deletion, comprehensive
compiler coverage, real GitHub/macOS validation and native Windows verification
remain outstanding. See VALIDATION_v070.txt. This is a local release candidate,
not a fully verified Apple SDK milestone.

v0.80 — Cloud Build RC (local verification only)
Open GitHub Actions > Guided cloud build and IPA export. See CLOUD_BUILD.txt
for complete instructions, signing requirements, recovery and limitations.
New guided workflow: GitHub CLI OAuth entry point, new private or existing
initialized repositories, workflow registration without overwrites, reviewed
snapshot publishing and commit correlation, scheme/target hints, runner/Xcode
selection, SPM resolution, live polling, diagnostics, artifact retrieval and
IPA inspection. Single-app ad hoc signing uses environment secrets and a
macOS verification report. No actual Apple SDK/GitHub signing or Windows
execution is claimed. The earlier feature-removal RC remains locally tested.


v0.85 — Interactive remote simulator RC (local verification only)
Build > Interactive remote simulator opens native screenshots with tap, swipe,
text entry and optional periodic refresh over SSH. Requires a separately
authorised persistent Mac, Xcode, a booted simulator and compatible idb.
Select the correct device screenshot pixel scale before using input.
Upload working copy freezes and reviews a local source archive, transfers it
through SSH to an isolated remote directory, verifies its SHA-256, and sets
the remote project path. Build / install / launch compiles the selected scheme
in isolated derived data, checks the product bundle ID, installs and launches.
See REMOTE_MAC.txt and VALIDATION_v085.txt for setup, safety and limitations.
Native Apple execution, actual SSH/idb communication and Windows execution
remain unverified. GitHub-hosted macOS jobs remain one-shot build/screenshot
jobs, not persistent interactive hosts.

v0.90 Windows distribution RC
See WINDOWS_DISTRIBUTION.txt for source launch, Windows build/installer and
GitHub packaging workflow, persistent working copies, dependency detection and
crash recovery. See VALIDATION_v090.txt for actual test results and limitations.
No executable or installer is included in this source release.

v0.95 Compatibility RC
----------------------
See COMPATIBILITY_v095.txt and VALIDATION_v095.txt. The editor now checks
loaded file bytes before saving, offers explicit reload, isolates per-file
Tk undo, and stores exact byte snapshots for visual edit undo. Folder imports
validate Windows paths, malformed assets are handled, and lexical indexing is
faster on large generated files. This is a locally verified RC, not a claim
of native Windows, real-world Apple SDK, or signing certification.

v1.0 RC1 — release acceptance candidate (NOT stable)
See RELEASE_ACCEPTANCE.txt and VALIDATION_v100rc1.txt. Includes a standalone
Xcode acceptance project, an Apple SDK live acceptance workflow, exact-byte
paired validation and Git publication checks, and reduced raw signing-secret
exposure. Native Windows, Apple SDK, signed IPA and real remote simulator
verification remain release gates. No compiled Windows binary in this ZIP.
