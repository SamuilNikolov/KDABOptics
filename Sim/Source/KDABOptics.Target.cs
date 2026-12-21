using UnrealBuildTool;
public class KDABOpticsTarget : TargetRules {
    public KDABOpticsTarget(TargetInfo target) : base(target) {
        Type = TargetType.Game;
        DefaultBuildSettings = BuildSettingsVersion.V5;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_6;
        ExtraModuleNames.Add("KDABOptics");
    }
}

