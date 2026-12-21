"""Optional camera studio profile. Pure settings, independent of benchmark configuration."""
# Empirical visibility presets, in Unreal fog-density units. Explicit user parameters win.
weather={
    'scattered':dict(sky_factor=2.25,fog_density=.0018),
    'clear':dict(sky_factor=2.15,fog_density=.00075),
    'haze':dict(sky_factor=2.25,fog_density=.008),
    'rain':dict(rain=.36,sky_factor=2.3,fog_density=.009),
    'storm':dict(sky_factor=2.65,fog_density=.019,coverage=1.,density=2.35),
    'snow':dict(sky_factor=2.2,fog_density=.016),
    'fog':dict(fog_density=.038),
    'overcast':dict(sky_factor=2.5,fog_density=.004,coverage=1.,density=1.25)
}

def renderer(args):
    if not (args.mode=='view' and args.hybrid and args.refined):
        raise ValueError('realistic mode requires the hybrid viewer')
    switches=['-OpticsRoof','-OpticsBoughs','-OpticsWoodline','-OpticsSheds','-OpticsMown',
              '-OpticsWet=-1','-OpticsDropMS=2','-OpticsDiffuse','-OpticsFabric','-OpticsPark',
              '-OpticsFanFinish']
    if getattr(args,'cloud_study',0):
        switches.append(f'-OpticsCloudStudy={args.cloud_study}')
    if getattr(args,'sun_stops',0.):
        switches.append(f'-OpticsDiskEV={args.sun_stops:g}')
    if getattr(args,'scatter_percent',0.):
        switches.append(f'-OpticsVeil={args.scatter_percent/100.:.9g}')
    if args.active<=2:
        switches+=['-OpticsSupports','-OpticsInset=1.35','-OpticsTerminal',
                   '-OpticsSolar','-OpticsIntegratedSun']
        if args.cube<=1536:
            switches+=['-OpticsCables','-OpticsPatina']
    elif not args.subject and args.cube<=1536:
        switches+=['-OpticsCables','-OpticsShoulder=.5','-OpticsAisle=1']
    if args.active<=2 and args.cube<=1280 and not args.horizon:
        switches+=['-OpticsRidge=1','-OpticsSteadySite']
    if args.active<=2 and args.grid>=2:
        switches+=['-OpticsFleetAA']
    if args.active<=2 or (not args.subject and args.projection!='rectilinear'):
        switches+=['-OpticsDrift']
    return switches

def camera_response(enabled):
    return dict(sigma_center_px=.35,sigma_rim_px=.76,falloff_ev=.38 if enabled else .63,fringe_px=.30)

def sunlight_lift(preset,elevation):
    # Measured at 9.78 degrees. Taper smoothly on either side so this
    # daylight calibration does not brighten night or midday frames.
    if preset not in ('scattered','clear','haze'):return 0.
    a=min(1.,max(0.,min(elevation/8.,(22.-elevation)/10.)))
    return a*a*(3.-2.*a)

def compensation(preset,elevation=90.):
    if preset=='overcast':return .67
    return .33+.67*sunlight_lift(preset,elevation) if preset in ('scattered','clear','haze') else 0.
