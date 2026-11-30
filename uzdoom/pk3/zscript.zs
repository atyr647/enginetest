version "4.12"

// ---------------------------------------------------------------------------
// UZDoom engine showcase: neutral tech demo actors.
// Everything here exists to exercise engine features (models, dynamic lights,
// particles, scripted cameras); none of it is game design.
// ---------------------------------------------------------------------------

class SC_Util play
{
	static TextureID Tex(String name)
	{
		return TexMan.CheckForTexture(name, TexMan.Type_Any);
	}

	static void Particle(Actor origin, Vector3 pos, Vector3 vel, Vector3 accel, Color c, String tex,
		int style, double size, double sizestep, int life, double alpha, int flags = SPF_FULLBRIGHT,
		double roll = 0, double rollvel = 0)
	{
		FSpawnParticleParams p;
		p.color1 = c;
		p.texture = Tex(tex);
		p.style = style;
		p.flags = flags;
		p.lifetime = life;
		p.size = size;
		p.sizestep = sizestep;
		p.pos = pos;
		p.vel = vel;
		p.accel = accel;
		p.startalpha = alpha;
		p.fadestep = -1;
		p.startroll = roll;
		p.rollvel = rollvel;
		origin.Level.SpawnParticle(p);
	}
}

class SC_Base : Actor
{
	Default
	{
		+NOGRAVITY
		+DONTSPLASH
		+NOTONAUTOMAP
		Radius 8;
		Height 16;
	}
}

class SC_Effect : SC_Base
{
	Default
	{
		+NOINTERACTION
		+NOBLOCKMAP
	}
}

class SC_ZDRayInfo : SC_Effect
{
	States { Spawn: TNT1 A -1; Stop; }
}

// ---------------------------------------------------------------------------
// fire, torches, braziers, lanterns
// ---------------------------------------------------------------------------

class SC_Flame : SC_Effect
{
	double emberRate;
	double smokeRate;

	Default
	{
		RenderStyle "Add";
		Alpha 0.95;
		Scale 0.22;
		+BRIGHT
		+FORCEYBILLBOARD
	}

	override void Tick()
	{
		Super.Tick();
		if (isFrozen()) return;
		if (emberRate > 0 && frandom(0, 1) < emberRate)
		{
			SC_Util.Particle(self, pos + (frandom(-3, 3), frandom(-3, 3), 18 * scale.y / 0.22),
				(frandom(-0.4, 0.4), frandom(-0.4, 0.4), frandom(0.6, 1.6)), (frandom(-0.02, 0.02), frandom(-0.02, 0.02), 0.01),
				Color(255, random(150, 220), random(40, 90)), "PSPARK", STYLE_Add, frandom(1.5, 3.0), -0.02,
				random(45, 90), 1.0);
		}
		if (smokeRate > 0 && frandom(0, 1) < smokeRate)
		{
			SC_Util.Particle(self, pos + (frandom(-2, 2), frandom(-2, 2), 30 * scale.y / 0.22),
				(frandom(-0.15, 0.15) + 0.12, frandom(-0.15, 0.15), frandom(0.5, 0.9)), (0, 0, 0.004),
				Color(60, 55, 55), "PSMOKE", STYLE_Translucent, frandom(8, 12), 0.35, random(90, 140), 0.35,
				SPF_ROLL, frandom(0, 360), frandom(-1.5, 1.5));
		}
	}

	States
	{
	Spawn:
		FLAM ABCDEFGH 2;
		Loop;
	}
}

class SC_Torch : SC_Base
{
	Default { +NOINTERACTION }

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		Vector3 tip = pos + (cos(angle) * 12, sin(angle) * 12, 5);
		let f = SC_Flame(Spawn("SC_Flame", tip));
		if (f)
		{
			f.emberRate = 0.25;
			f.smokeRate = 0.12;
			f.A_AttachLight('fire', DynamicLight.RandomFlickerLight, Color(255, 140, 60), 150, 176,
				DynamicLight.LF_ATTENUATE, (0, 0, 14), 0.08);
		}
	}

	States { Spawn: SCON A -1; Stop; }
}

class SC_Coals : SC_Effect
{
	Default { +BRIGHT }
	States { Spawn: COAL A -1; Stop; }
}

class SC_Brazier : SC_Base
{
	Default
	{
		+SOLID
		Radius 20;
		Height 48;
	}

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		Spawn("SC_Coals", pos);
		let f = SC_Flame(Spawn("SC_Flame", pos + (0, 0, 40)));
		if (f)
		{
			f.A_SetScale(0.62, 0.62);
			f.emberRate = 0.9;
			f.smokeRate = 0.35;
			f.A_AttachLight('fire', DynamicLight.RandomFlickerLight, Color(255, 120, 45), 230, 268,
				DynamicLight.LF_ATTENUATE, (0, 0, 30), 0.09);
		}
	}

	States { Spawn: BRAZ A -1; Stop; }
}

class SC_LanternGlow : SC_Effect
{
	Default { +BRIGHT }
	States { Spawn: LGLO A -1; Stop; }
}

class SC_Lantern : SC_Base
{
	Default { +NOINTERACTION }

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		Spawn("SC_LanternGlow", pos);
		A_AttachLight('lamp', DynamicLight.FlickerLight, Color(255, 185, 105), 150, 158,
			DynamicLight.LF_ATTENUATE, (0, 0, -16), 0.15);
	}

	States { Spawn: LANT A -1; Stop; }
}

class SC_LampPost : SC_Base
{
	Default
	{
		+SOLID
		Radius 8;
		Height 120;
	}

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		let l = Spawn("SC_Lantern", pos + (cos(angle) * 22, sin(angle) * 22, 106));
		if (l) l.angle = angle;
	}

	States { Spawn: LPST A -1; Stop; }
}

// coloured paper lantern hung under each stall awning
class SC_PaperLantern : SC_Effect
{
	Default { +BRIGHT }
	States
	{
	Spawn:
		PLAN A -1;
		Stop;
	Red:
		PLAN B -1;
		Stop;
	Green:
		PLAN C -1;
		Stop;
	Blue:
		PLAN D -1;
		Stop;
	}
}

// ---------------------------------------------------------------------------
// static props
// ---------------------------------------------------------------------------

class SC_Stall : SC_Base
{
	Default
	{
		+SOLID
		Radius 40;
		Height 100;
	}

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		static const Name skins[] = { "SC_Stall0", "SC_Stall1", "SC_Stall2" };
		int v = clamp(args[0], 0, 2);
		if (GetClass() == "SC_Stall")
		{
			let s = Spawn(skins[v], pos);
			if (s) { s.angle = angle; s.args[0] = v; }
			Destroy();
			return;
		}
		// hang a coloured lantern under the front edge of the awning
		Vector2 front = (cos(angle - 90), sin(angle - 90)) * 46;
		let pl = Spawn("SC_PaperLantern", pos + (front.x, front.y, 86));
		if (pl)
		{
			Color c;
			if (v == 0) { pl.SetStateLabel("Red"); c = Color(255, 70, 40); }
			else if (v == 1) { pl.SetStateLabel("Green"); c = Color(110, 255, 120); }
			else { pl.SetStateLabel("Blue"); c = Color(90, 150, 255); }
			pl.A_AttachLight('paper', DynamicLight.PointLight, c, 120, 0, DynamicLight.LF_ATTENUATE);
		}
	}

	States { Spawn: STAL A -1; Stop; }
}
class SC_Stall0 : SC_Stall {}
class SC_Stall1 : SC_Stall {}
class SC_Stall2 : SC_Stall {}

class SC_Crate : SC_Base
{
	Default { +SOLID Radius 16; Height 32; }
	States { Spawn: CRAT A -1; Stop; }
}

class SC_Barrel : SC_Base
{
	Default { +SOLID Radius 15; Height 36; }
	States { Spawn: BARL A -1; Stop; }
}

class SC_Sack : SC_Base
{
	Default { +SOLID Radius 12; Height 30; }
	States { Spawn: SACK A -1; Stop; }
}

class SC_Cypress : SC_Base
{
	Default { +SOLID Radius 12; Height 180; }
	States { Spawn: CYPR A -1; Stop; }
}

class SC_Oak : SC_Base
{
	Default { +SOLID Radius 12; Height 160; }
	States { Spawn: OAKT A -1; Stop; }
}

class SC_Pole : SC_Effect
{
	States { Spawn: POLE A -1; Stop; }
}

class SC_Bunting : SC_Effect
{
	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		for (int s = -1; s <= 1; s += 2)
		{
			Vector2 p = pos.xy + (cos(angle), sin(angle)) * 256 * s;
			Spawn("SC_Pole", (p.x, p.y, floorz));
		}
	}
	States { Spawn: BUNT A -1; Stop; }
}

class SC_LanternBulbs : SC_Effect
{
	Default { +BRIGHT }
	States { Spawn: LBUL A -1; Stop; }
}

class SC_LightPoint : SC_Effect
{
	States { Spawn: TNT1 A -1; Stop; }
}

class SC_LanternString : SC_Effect
{
	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		Spawn("SC_LanternBulbs", pos);
		for (int s = -1; s <= 1; s += 2)
		{
			Vector2 p = pos.xy + (cos(angle), sin(angle)) * 256 * s;
			Spawn("SC_Pole", (p.x, p.y, floorz));
		}
		for (int k = -1; k <= 1; k++)
		{
			double t = k * 0.5;
			Vector2 p = pos.xy + (cos(angle), sin(angle)) * 256 * t;
			let l = Spawn("SC_LightPoint", (p.x, p.y, pos.z - 40 * (1 - t * t) - 12));
			if (l) l.A_AttachLight('str', DynamicLight.PulseLight, Color(255, 200, 120), 130, 120,
				DynamicLight.LF_ATTENUATE, (0, 0, 0), 2.0 + k * 0.3);
		}
	}
	States { Spawn: LSTR A -1; Stop; }
}

// ---------------------------------------------------------------------------
// animated models
// ---------------------------------------------------------------------------

class SC_Banner : SC_Effect
{
	Default { +INTERPOLATEANGLES }
	States
	{
	Spawn:
		BANR ABCDEFGHIJKLMNOPQRSTUVWX 3;
		Loop;
	}
}

class SC_Figure : SC_Base
{
	Default
	{
		+SOLID
		Radius 14;
		Height 60;
	}

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		static const Name skins[] = { "SC_Figure0", "SC_Figure1", "SC_Figure2" };
		if (GetClass() == "SC_Figure")
		{
			let s = Spawn(skins[clamp(args[0], 0, 2)], pos);
			if (s)
			{
				s.angle = angle;
				// desynchronise the idle loops
				int skip = random(0, 39);
				for (int i = 0; i < skip; i++) s.SetState(s.CurState.NextState);
			}
			Destroy();
		}
	}

	States
	{
	Spawn:
		FIGA ABCDEFGHIJKLMNOPQRST 3;
		FIGB ABCDEFGHIJKLMNOPQRST 3;
		Loop;
	}
}
class SC_Figure0 : SC_Figure {}
class SC_Figure1 : SC_Figure {}
class SC_Figure2 : SC_Figure {}

class SC_Ring : SC_Effect
{
	Vector3 spin;
	Default { +INTERPOLATEANGLES }
	override void Tick()
	{
		Super.Tick();
		if (isFrozen()) return;
		A_SetAngle(angle + spin.x, SPF_INTERPOLATE);
		A_SetPitch(pitch + spin.y, SPF_INTERPOLATE);
		A_SetRoll(roll + spin.z, SPF_INTERPOLATE);
	}
	States
	{
	Spawn:
		RING A -1;
		Stop;
	R1:
		RING B -1;
		Stop;
	R2:
		RING C -1;
		Stop;
	Core:
		RING D -1;
		Stop;
	}
}

class SC_Armillary : SC_Base
{
	Default { +NOINTERACTION }
	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		SetZ(floorz);
		Vector3 c = pos + (0, 0, 54 + 44);
		let r0 = SC_Ring(Spawn("SC_Ring", c));
		let r1 = SC_Ring(Spawn("SC_Ring", c));
		let r2 = SC_Ring(Spawn("SC_Ring", c));
		let core = SC_Ring(Spawn("SC_Ring", c));
		r0.spin = (0.55, 0, 0);
		r1.SetStateLabel("R1"); r1.spin = (0.2, 0.7, 0); r1.pitch = 60;
		r2.SetStateLabel("R2"); r2.spin = (-0.3, 0, 0.9); r2.roll = 30;
		core.SetStateLabel("Core"); core.spin = (0.25, 0, 0); core.pitch = 23.5;
		// cool underwater glow in the basin, contrasting the warm fire light
		let uw = Spawn("SC_LightPoint", pos + (0, 0, -30));
		if (uw) uw.A_AttachLight('pool', DynamicLight.PulseLight, Color(60, 170, 210), 190, 160,
			DynamicLight.LF_ATTENUATE, (0, 0, 0), 3.0);
		let top = Spawn("SC_LightPoint", c + (0, 0, 70));
		if (top) top.A_AttachLight('spot', DynamicLight.PointLight, Color(255, 220, 170), 260, 0,
			DynamicLight.LF_ATTENUATE | DynamicLight.LF_SPOT, (0, 0, 0), 0, 18, 34, -90);
	}
	States { Spawn: PEDE A -1; Stop; }
}

// ---------------------------------------------------------------------------
// particle emitters
// ---------------------------------------------------------------------------

class SC_FountainSpray : SC_Effect
{
	override void Tick()
	{
		Super.Tick();
		if (isFrozen()) return;
		double base = floorz;
		for (int j = 0; j < 8; j++)
		{
			double a = j * 45 + 22.5 + frandom(-4, 4);
			double sp = frandom(2.0, 2.4);
			Vector3 p = (pos.x + cos(a) * 20, pos.y + sin(a) * 20, base + 46);
			SC_Util.Particle(self, p, (cos(a) * sp, sin(a) * sp, frandom(2.4, 2.9)), (0, 0, -0.22),
				Color(200, 235, 255), "PGLOW", STYLE_Add, frandom(3, 5), 0.05, 30, 0.55);
		}
		if (random(0, 2) == 0)
		{
			double a = frandom(0, 360);
			double r = frandom(60, 110);
			SC_Util.Particle(self, (pos.x + cos(a) * r, pos.y + sin(a) * r, base - 40),
				(frandom(-0.2, 0.2), frandom(-0.2, 0.2), frandom(0.2, 0.5)), (0, 0, -0.005),
				Color(190, 220, 240), "PSMOKE", STYLE_Add, 14, 0.3, 50, 0.12, SPF_ROLL, frandom(0, 360), 0.5);
		}
	}
	States { Spawn: TNT1 A -1; Stop; }
}

class SC_Firefly : SC_Effect
{
	Vector3 home;
	double ph1, ph2, ph3;
	bool lit;

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		home = pos;
		ph1 = frandom(0, 360); ph2 = frandom(0, 360); ph3 = frandom(0, 360);
		if (lit) A_AttachLight('fly', DynamicLight.PulseLight, Color(170, 255, 90), 36, 20, DynamicLight.LF_ATTENUATE, (0, 0, 0), 1.3);
	}

	override void Tick()
	{
		Super.Tick();
		if (isFrozen()) return;
		ph1 += 0.9; ph2 += 1.3; ph3 += 2.1;
		Vector3 np = home + (sin(ph1) * 60 + sin(ph3 * 0.7) * 20, cos(ph2) * 60 + sin(ph1 * 1.7) * 15, 24 + sin(ph3) * 18);
		SetOrigin(np, true);
		double blink = 0.5 + 0.5 * sin(ph3 * 1.9);
		SC_Util.Particle(self, pos, (0, 0, 0), (0, 0, 0), Color(190, 255, 110), "PGLOW", STYLE_Add,
			3 + 3 * blink, 0, 2, 0.4 + 0.6 * blink);
	}
	States { Spawn: TNT1 A -1; Stop; }
}

class SC_FireflySwarm : SC_Effect
{
	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		for (int i = 0; i < 18; i++)
		{
			Vector3 p = pos + (frandom(-160, 160), frandom(-160, 160), 0);
			let f = SC_Firefly(Spawn("SC_Firefly", (p.x, p.y, pos.z)));
			if (f)
			{
				f.lit = (i == 0);
				let sec = Level.PointInSector(p.xy);
				f.SetZ(sec.floorplane.ZatPoint(p.xy));
			}
		}
	}
	States { Spawn: TNT1 A -1; Stop; }
}

class SC_Smoke : SC_Effect
{
	override void Tick()
	{
		Super.Tick();
		if (isFrozen()) return;
		if (random(0, 3) == 0)
		{
			SC_Util.Particle(self, pos + (frandom(-4, 4), frandom(-4, 4), 0),
				(frandom(0.1, 0.3), frandom(-0.1, 0.1), frandom(0.5, 0.8)), (0.004, 0, 0.001),
				Color(70, 64, 72), "PSMOKE", STYLE_Translucent, frandom(14, 20), 0.45, random(160, 220), 0.4,
				SPF_ROLL, frandom(0, 360), frandom(-1, 1));
		}
	}
	States { Spawn: TNT1 A -1; Stop; }
}

// ---------------------------------------------------------------------------
// sky: equirectangular panorama dome + slowly rotating translucent cloud dome,
// rendered through the map's SkyViewpoint portal
// ---------------------------------------------------------------------------

class SC_CloudDome : SC_Effect
{
	Default
	{
		+BRIGHT
		+INTERPOLATEANGLES
		RenderStyle "Translucent";
		Alpha 1.0;
	}
	override void Tick()
	{
		Super.Tick();
		A_SetAngle(angle + 0.012, SPF_INTERPOLATE);
	}
	States { Spawn: CLOU A -1; Stop; }
}

class SC_SkyDome : SC_Effect
{
	Default { +BRIGHT }
	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		Spawn("SC_CloudDome", pos);
	}
	States { Spawn: SKYD A -1; Stop; }
}

// ---------------------------------------------------------------------------
// camera director: fixed screenshot views and a scripted spline flythrough.
// Controlled by cvars sc_view (fixed view index, -1 = off) and sc_fly (1 = run).
// ---------------------------------------------------------------------------

class SC_Cam : Actor
{
	Default
	{
		+NOGRAVITY
		+NOINTERACTION
		+NOBLOCKMAP
		+INTERPOLATEANGLES
		CameraHeight 0;
		Radius 1;
		Height 2;
	}
	States { Spawn: TNT1 A -1; Stop; }
}

class SC_Director : EventHandler
{
	SC_Cam cam;
	int flyStart;
	int lastView;
	bool flying;
	Array<double> kx, ky, kz, kyaw, kpitch, kdur;

	void Key(double x, double y, double z, double yaw, double pitch, double dur)
	{
		kx.Push(x); ky.Push(y); kz.Push(z); kyaw.Push(yaw); kpitch.Push(pitch); kdur.Push(dur);
	}

	override void WorldLoaded(WorldEvent e)
	{
		lastView = -2;
		// flythrough keyframes: x, y, z(absolute), yaw, pitch(+ = down), seconds to next key
		Key(-960,  -560,  96,   35,  2, 5);    // overlook, looking across the plaza
		Key(-720,  -200,  80,   10,  0, 5);
		Key(-400,  -60,   72,    5, -4, 5);    // approach the fountain
		Key(-150,  -230,  70,   60, -12, 5);   // armillary sphere + spray
		Key( 150,  -120,  64,  110, -2, 5);
		Key( 300,   260,  88,  170,  2, 5);    // stalls, lanterns
		Key( 660,   300,  60,  -60,  8, 5);    // bridge from above
		Key( 760,   480, -70,  -90, -4, 5);    // descend to towpath, under the bridge
		Key( 760,  -120, -72,  -90,  0, 5);
		Key( 680,  -560,  40,  150, -6, 5);    // climb back up
		Key( 300,   780, 150,  200,  6, 5);    // ramp toward the wall
		Key( 0,    1200, 330,  240, 14, 5);    // wall walk over the town
		Key(-900,  1200, 340,  200, 10, 5);    // toward the sunset over the valley
		Key(-1200,  600, 300,  180,  6, 5);
		Key(-1500,  200, 260,  195,  2, 0);
	}

	SC_Cam GetCam()
	{
		if (!cam)
		{
			cam = SC_Cam(Actor.Spawn("SC_Cam", players[consoleplayer].mo.pos));
		}
		return cam;
	}

	static double CR(double p0, double p1, double p2, double p3, double t)
	{
		double t2 = t * t;
		double t3 = t2 * t;
		return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3);
	}

	double KeyAt(Array<double> a, int i)
	{
		return a[clamp(i, 0, a.Size() - 1)];
	}

	void Place(Vector3 p, double yaw, double pitch, bool interp)
	{
		let c = GetCam();
		c.SetOrigin(p, interp);
		c.A_SetAngle(yaw, interp ? SPF_INTERPOLATE : 0);
		c.A_SetPitch(pitch, interp ? SPF_INTERPOLATE : 0);
		if (!interp) { c.ClearInterpolation(); }
		players[consoleplayer].camera = c;
	}

	override void WorldTick()
	{
		int view = CVar.FindCVar("sc_view").GetInt();
		bool fly = CVar.FindCVar("sc_fly").GetInt() != 0;
		if (fly)
		{
			if (!flying) { flying = true; flyStart = level.maptime; }
			double t = (level.maptime - flyStart) / double(TICRATE);
			int seg = 0;
			while (seg < kdur.Size() - 1 && t >= kdur[seg]) { t -= kdur[seg]; seg++; }
			if (seg >= kdur.Size() - 1)
			{
				seg = kdur.Size() - 2; t = kdur[seg];
			}
			double u = t / kdur[seg];
			// unwrap yaw relative to the current key so the camera never spins the long way round
			double y0 = KeyAt(kyaw, seg - 1), y1 = KeyAt(kyaw, seg), y2 = KeyAt(kyaw, seg + 1), y3 = KeyAt(kyaw, seg + 2);
			y0 = y1 + Actor.DeltaAngle(y1, y0);
			y2 = y1 + Actor.DeltaAngle(y1, y2);
			y3 = y2 + Actor.DeltaAngle(y2, y3);
			Vector3 p = (CR(KeyAt(kx, seg - 1), kx[seg], KeyAt(kx, seg + 1), KeyAt(kx, seg + 2), u),
				CR(KeyAt(ky, seg - 1), ky[seg], KeyAt(ky, seg + 1), KeyAt(ky, seg + 2), u),
				CR(KeyAt(kz, seg - 1), kz[seg], KeyAt(kz, seg + 1), KeyAt(kz, seg + 2), u));
			double yaw = CR(y0, y1, y2, y3, u);
			double pitch = CR(KeyAt(kpitch, seg - 1), kpitch[seg], KeyAt(kpitch, seg + 1), KeyAt(kpitch, seg + 2), u);
			Place(p, yaw, pitch, level.maptime != flyStart);
			return;
		}
		flying = false;
		if (view >= 0)
		{
			static const double vx[] = { -980, -150, 600, -360, -160, -1240, 760, 420 };
			static const double vy[] = { -600, -250, 520, 300, 1210, 1150, 560, -560 };
			static const double vz[] = {  96,   58, 140,  70, 340, 330, -76, 70 };
			static const double vyaw[] = { 30, 65, 220, 300, 250, 205, -88, 120 };
			static const double vpit[] = { 4, -14, 14, 2, 14, 6, -6, 0 };
			int i = clamp(view, 0, 7);
			Place((vx[i], vy[i], vz[i]), vyaw[i], vpit[i], false);
			lastView = view;
		}
		else if (lastView != -1 && cam)
		{
			players[consoleplayer].camera = players[consoleplayer].mo;
			lastView = -1;
		}
	}

	// screen-space sun position for the light-shaft post-process shader
	override void RenderOverlay(RenderEvent e)
	{
		double az = 200, el = 6;
		Vector3 sd = (cos(el) * cos(az), cos(el) * sin(az), sin(el));
		double yaw = e.ViewAngle, pit = e.ViewPitch;
		Vector3 fwd = (cos(yaw) * cos(pit), sin(yaw) * cos(pit), -sin(pit));
		Vector3 rgt = (sin(yaw), -cos(yaw), 0);
		Vector3 up = (cos(yaw) * sin(pit), sin(yaw) * sin(pit), cos(pit));
		double fz = sd dot fwd;
		double aspect = double(Screen.GetWidth()) / Screen.GetHeight();
		double fov = players[consoleplayer].fov;
		double th = tan(fov * 0.5) * (aspect / (4.0 / 3.0));
		double tv = th / aspect;
		double sx = 0.5, sy = 0.5, vis = 0;
		if (fz > 0.05)
		{
			sx = 0.5 + 0.5 * (sd dot rgt) / fz / th;
			sy = 0.5 + 0.5 * (sd dot up) / fz / tv;
			vis = clamp(fz * 1.5 - 0.3, 0, 1) * clamp(1.5 - max(abs(sx - 0.5), abs(sy - 0.5)), 0, 1);
		}
		PPShader.SetUniform2f("SCRays", "sunPos", (sx, sy));
		PPShader.SetUniform1f("SCRays", "sunVis", vis);
	}
}
