using UnrealBuildTool;
public class KDABOpticsEditorTarget : TargetRules {
    public KDABOpticsEditorTarget(TargetInfo target) : base(target) {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.V5;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_6;
        ExtraModuleNames.Add("KDABOptics");
    }
}

