/*
 * Builds the decorative scene client-side from the BSP entity lump.
 * misc_model         -> animated IQM entity
 * misc_emitter       -> scripted particle effect fed every frame
 * misc_swinglantern  -> pendulum lantern + shadow-casting dynamic light
 * info_shot          -> named camera (director)
 * info_campath       -> spline flythrough control point
 */

float() model_predraw =
{
	// .frame selects the IQM animation; frame1time is the time into it.
	self.frame1time = time + self.sc_phase;
	return PREDRAW_AUTOADD;
};

void(entity e, string key, string value) apply_key =
{
	switch (key)
	{
	case "classname":  e.classname = value; break;
	case "origin":     e.origin = stov(value); break;
	case "angles":     e.angles = stov(value); break;
	case "angle":      e.angles = [0, stof(value), 0]; break;
	case "model":      e.model = value; break;
	case "scale":      e.scale = stof(value); break;
	case "_color":     e.sc_color = stov(value); break;
	case "frame":      e.frame = stof(value); break;
	case "effect":     e.message = value; break;
	case "targetname": e.targetname = value; break;
	case "time":       e.sc_time = stof(value); break;
	case "index":      e.sc_index = stof(value); break;
	case "length":     e.sc_length = stof(value); break;
	case "radius":     e.sc_radius = stof(value); break;
	default: break;
	}
};

float(string fx) emitter_rate =
{
	switch (fx)
	{
	case "showcase.torchfire":   return 24;
	case "showcase.brazier":     return 30;
	case "showcase.fireflies":   return 4;
	case "showcase.fountain":    return 45;
	case "showcase.fountainmist":return 10;
	}
	return 10;
};

void(entity e) spawn_misc_model =
{
	precache_model(e.model);
	setmodel(e, e.model);
	setorigin(e, e.origin);
	if (e.sc_color != '0 0 0')
		e.colormod = e.sc_color;
	if (!e.scale)
		e.scale = 1;
	e.sc_phase = (e.origin_x * 0.013 + e.origin_y * 0.007) - floor(e.origin_x * 0.013 + e.origin_y * 0.007);
	e.sc_phase *= 10;
	if (strstrofs(e.model, "lantern") >= 0)
	{
		e.effects |= EF_NOSHADOW;    // hanging paper lanterns: light source inside, don't occlude it
		e.renderflags |= RF_NOSHADOW;
	}
	e.drawmask = MASK_ENGINE;
	e.predraw = model_predraw;
};

void(entity e) spawn_emitter =
{
	e.sc_effect = particleeffectnum(e.message);
	e.sc_rate = emitter_rate(e.message);
	e.sc_accum = random();
	e.chain = emitters;
	emitters = e;
};

void(entity e) spawn_swinglantern =
{
	if (!e.sc_length) e.sc_length = 40;
	if (!e.sc_radius) e.sc_radius = 300;
	if (e.sc_color == '0 0 0') e.sc_color = '1 0.75 0.45';
	e.sc_base = e.origin;
	precache_model("models/lantern.iqm");
	setmodel(e, "models/lantern.iqm");
	e.colormod = e.sc_color;
	e.renderflags |= RF_NOSHADOW;
	e.drawmask = MASK_ENGINE;
	e.sc_light = -1;
	e.chain = swingers;
	swingers = e;
};

void() add_campath =
{
	// insertion sort by index into the path arrays
	numpath = 0;
	entity e;
	for (e = nextent(world); e; e = nextent(e))
	{
		if (e.classname != "info_campath")
			continue;
		if (numpath >= 32)
			break;
		float i = numpath;
		while (i > 0)
		{
			if (path_ent[i - 1].sc_time <= e.sc_time)
				break;
			path_ent[i] = path_ent[i - 1];
			i--;
		}
		path_ent[i] = e;
		numpath++;
	}
};

void() parse_world =
{
	string tok;
	entity e;
	float n = 0;

	tok = getentitytoken("");      // resets the tokenizer to the map's entity lump
	if (tok == "")
		tok = getentitytoken();
	while (tok == "{")
	{
		e = spawn();
		while (1)
		{
			string key = getentitytoken();
			if (key == "}" || key == "")
				break;
			apply_key(e, key, getentitytoken());
		}
		switch (e.classname)
		{
		case "misc_model":        spawn_misc_model(e); n++; break;
		case "misc_emitter":      spawn_emitter(e); n++; break;
		case "misc_swinglantern": spawn_swinglantern(e); n++; break;
		case "info_shot":         e.chain = shots; shots = e; break;
		case "info_campath":      break;
		default:                  remove(e); break;
		}
		tok = getentitytoken();
	}
	add_campath();
	print(sprintf("^3showcase:^7 %g scene entities, %g campath points\n", n, numpath));
};

// ------------------------------------------------------------------ per-frame
void() run_emitters =
{
	entity e;
	if (!autocvar_sc_particles)
		return;
	for (e = emitters; e; e = e.chain)
	{
		e.sc_accum += frametime * e.sc_rate;
		if (e.sc_accum > 8)
			e.sc_accum = 8;
		while (e.sc_accum >= 1)
		{
			pointparticles(e.sc_effect, e.origin, '0 0 0', 1);
			e.sc_accum -= 1;
		}
	}
};

void() run_swingers =
{
	entity e;
	for (e = swingers; e; e = e.chain)
	{
		// two-axis pendulum with a slow gust envelope
		float t = time + e.sc_base_x * 0.01;
		float gust = 0.6 + 0.4 * sin(t * 0.37);
		float ax = 14 * gust * sin(t * 1.9);
		float ay = 7 * gust * sin(t * 1.3 + 1.1);
		e.angles = [ax, 0, ay];
		makevectors(e.angles);
		vector down = -v_up;
		e.origin = e.sc_base + down * e.sc_length;
		setorigin(e, e.origin);

		// iron chain: a thin camera-facing strip from the pivot to the lantern top
		vector side = normalize(crossproduct(down, getviewprop(VF_ORIGIN) - e.sc_base)) * 0.6;
		R_BeginPolygon("showcase/chain", 0, 0);
		R_PolygonVertex(e.sc_base - side, '0 0', '1 1 1', 1);
		R_PolygonVertex(e.sc_base + side, '1 0', '1 1 1', 1);
		R_PolygonVertex(e.origin + side, [1, e.sc_length / 4], '1 1 1', 1);
		R_PolygonVertex(e.origin - side, [0, e.sc_length / 4], '1 1 1', 1);
		R_EndPolygon();

		if (autocvar_sc_dlights)
		{
			float flick = 0.92 + 0.05 * sin(time * 13.1 + e.sc_base_y) + 0.03 * sin(time * 27.7);
			vector lorg = e.origin + down * 14;
			float l = dynamiclight_add(lorg, e.sc_radius * flick, e.sc_color * 2.2 * flick, 0, "", 0);
			dynamiclight_set(l, LFIELD_CORONA, 0.5);
			dynamiclight_set(l, LFIELD_CORONASCALE, 0.35);
		}
	}
};
