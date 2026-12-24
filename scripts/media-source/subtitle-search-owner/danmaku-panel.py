"""Compile the real TV panel and SideSheet binding lifecycle with Java UI doubles."""
import ast, runpy, subprocess, sys, tempfile
from pathlib import Path
HERE = Path(__file__).resolve().parent
helpers = runpy.run_path(str(HERE / "check.py"))
extract, oid = helpers["extract"], helpers["oid"]

def run(mode):
    base = HERE.parents[2] / "app/src/main/java/com/fongmi/android/tv/ui/dialog"
    panel, dialog = base/"DanmakuSettingPanel.java", base/"DanmakuSettingDialog.java"
    assert oid(panel) == "d7ab1ebde11e04e2382054a475ab718ff7213eee"
    assert oid(dialog) == "d3b2a63ce57f50e9389ced5521c4c2d1d1776b4d"
    generator = HERE.parent / "tv-source.py"
    g = runpy.run_path(str(generator))
    source = g["tv_danmaku_offset_owner"](panel.read_text())
    tree = ast.parse(generator.read_text())
    stage = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == "stage")
    assert 'DanmakuSettingPanel.java": lambda s: tv_danmaku_setting_control_owner(tv_danmaku_offset_owner(s))' in ast.get_source_segment(generator.read_text(), stage)
    if mode == "candidate":
        source = g["tv_danmaku_setting_control_owner"](source)
    signatures = (
        "void bind() {", "void release() {", "void onFontSelected(@Nullable ExternalFont.Item font) {",
        "private void bindTiming() {", "private void bindReset() {", "private boolean onResetLong(View view) {",
        "private void onReset(View view) {", "private void resetAppearance() {",
        "private void resetTiming() {", "private void resetDensity() {",
        "private void resetDisplay() {", "private void resetAll() {",
        "private void showTab(int index) {", "private MaterialButton[] getTabs() {",
        "private void selectTimeOffset(long value) {", "private void applyConfig() {",
        "private void setupFloat(Slider slider, TextView label, float value, String format, Consumer<Float> setter) {",
        "private void setupMs(Slider slider, TextView label, long valueMs, LongConsumer setter) {",
        "private void setupSlider(Slider slider, TextView label, float initial, Function<Float, String> formatter, Consumer<Float> setter) {",
        "private void setupSwitch(CompoundButton button, boolean value, Consumer<Boolean> setter, Runnable after) {",
        "private void setupSwitch(CompoundButton button, boolean value, Consumer<Boolean> setter) {",
        "private void setupChip(ChipGroup group, int initialMode, IntUnaryOperator chipForMode, IntUnaryOperator modeForChip, IntConsumer onChange) {")
    if mode == "candidate":
        signatures += ("private boolean activePanel() {", "private Object bindControl(View control) {",
                       "private boolean acceptsControl(View control, View source, Object owner) {")
    constructor = extract(source, "DanmakuSettingPanel(DialogDanmakuSettingBinding binding, PlayerManager player, ExternalFontSelector fontSelector) {")
    fields = source[source.index("    private final DialogDanmakuSettingBinding binding;"):source.index("    DanmakuSettingPanel(")]
    lifecycle = extract(dialog.read_text().split("public static final class SideSheet",1)[1], "private void bindPlayer(PlayerManager player) {").replace("new DanmakuSettingPanel(", "new Panel(")
    code = (HERE/"DanmakuPanelHarness.java.in").read_text()
    code = code.replace("@@FIELDS@@", fields).replace("@@CONSTRUCTOR@@", constructor.replace("DanmakuSettingPanel(", "Panel(",1))
    code = code.replace("@@PANEL@@", "\n".join(extract(source,x) for x in signatures)).replace("@@LIFECYCLE@@", lifecycle)
    assert "@@" not in code
    with tempfile.TemporaryDirectory() as temp:
        out=Path(temp)/"DanmakuPanelCase.java";out.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",temp,str(out)],check=True)
        r=subprocess.run(["java","-cp",temp,"DanmakuPanelCase"],capture_output=True,text=True)
        print(r.stdout,end="")
        if r.stderr:
            print(r.stderr); return 3
        if mode == "baseline":
            return 0 if r.returncode==2 and 'DANMAKU_PANEL_CONTROL_OWNER 5/16 FAILURES retired_panel_queued_slider_inert,retired_panel_queued_switch_inert,retired_panel_queued_chip_inert,retired_panel_queued_reset_inert,released_manager_without_view_rebind,old_slider_after_rebind,old_switch_after_rebind,old_chip_after_rebind,previous_panel_callback_after_new_player,old_font_after_release,binding_event_source_identity' in r.stdout else 4
        return 0 if r.returncode==0 and "DANMAKU_PANEL_CONTROL_OWNER 16/16 FAILURES " in r.stdout else 5
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv)>1 else "candidate"
    assert mode in ("baseline","candidate") and len(sys.argv)<=2
    raise SystemExit(run(mode))
