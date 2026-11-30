/*
 * FTEQW showcase - CSQC entry points: init, world load, per-frame scene + sun.
 */

void(float apilevel, string enginename, float engineversion) CSQC_Init =
{
	registercvar("sc_fly", "0");
	registercvar("sc_flyspeed", "1");
	registercvar("sc_flyloop", "1");
	registercvar("sc_view", "");
	registercvar("sc_sun", "1");
	registercvar("sc_sunscale", "1");
	registercvar("sc_dlights", "1");
	registercvar("sc_particles", "1");
	registercvar("sc_fov", "0");
	registercvar("sc_hud", "0");
	registercvar("sc_drift", "1");
	registercvar("sc_autoshot", "");
	registercvar("sc_autoshot_delay", "4");
	registercvar("sc_autoshot_prefix", "");
	registercommand("sc_next", "Cycle to the next info_shot camera");
	registercommand("sc_free", "Free noclip camera");
	registercommand("sc_shots", "List the named camera shots");
};

float(string cmd) CSQC_ConsoleCommand =
{
	tokenize(cmd);
	switch (argv(0))
	{
	case "sc_next":
		cvar_set("sc_fly", "0");
		director_cycle();
		return TRUE;
	case "sc_free":
		cvar_set("sc_fly", "0");
		cvar_set("sc_view", "free");
		return TRUE;
	case "sc_shots":
		entity e;
		for (e = shots; e; e = e.chain)
			print(sprintf("  %s  @ %v\n", e.targetname, e.origin));
		return TRUE;
	}
	return FALSE;
};

void() CSQC_WorldLoaded =
{
	parse_world();
	world_ready = TRUE;
};

// The dusk sun: one realtime light with an orthographic shadowmap that follows the camera.
// Direction matches the skybox sun (yaw 200, elevation 9 degrees) and the baked _sun_mangle.
void(vector vieworg) update_sun =
{
	if (!autocvar_sc_sun || !cvar("r_shadow_realtime_world"))
	{
		if (sun_light >= 0)
			dynamiclight_set(sun_light, LFIELD_RADIUS, 0);
		return;
	}
	float yaw = 200, elev = 9;
	sun_dir = [cos(yaw * M_PI / 180) * cos(elev * M_PI / 180), sin(yaw * M_PI / 180) * cos(elev * M_PI / 180), sin(elev * M_PI / 180)];
	vector col = [1.0, 0.56, 0.30] * 0.9 * autocvar_sc_sunscale;
	if (sun_light < 0)
	{
		sun_light = dynamiclight_spawnstatic(vieworg + sun_dir * 4000, 8000, col);
		dynamiclight_set(sun_light, LFIELD_FLAGS, LFLAG_REALTIMEMODE | LFLAG_ORTHOSUN);
		dynamiclight_set(sun_light, LFIELD_AMBIENTSCALE, 0);
		dynamiclight_set(sun_light, LFIELD_DIFFUSESCALE, 1);
		dynamiclight_set(sun_light, LFIELD_SPECULARSCALE, 1.5);
	}
	dynamiclight_set(sun_light, LFIELD_ORIGIN, vieworg + sun_dir * 4000);
	dynamiclight_set(sun_light, LFIELD_ANGLES, vectoangles(-sun_dir));
	dynamiclight_set(sun_light, LFIELD_RADIUS, 8000);
	dynamiclight_set(sun_light, LFIELD_COLOUR, col);
};

void() run_autoshot =
{
	if (autocvar_sc_autoshot == "" || !world_ready)
		return;
	float n = tokenize(autocvar_sc_autoshot);
	if (!autoshot_next)
	{
		autoshot_next = time + autocvar_sc_autoshot_delay;
		autoshot_idx = 0;
		autoshot_state = 0;
	}
	if (autoshot_idx >= n)
	{
		localcmd("quit\n");
		cvar_set("sc_autoshot", "");
		return;
	}
	string name = argv(autoshot_idx);
	if (name == "fly")
	{
		cvar_set("sc_view", "");
		if (!autocvar_sc_fly)
			cvar_set("sc_fly", "1");
	}
	else if (substring(name, 0, 4) == "fly@")
	{
		// fly@T: freeze the flythrough at time T
		cvar_set("sc_view", "");
		cvar_set("sc_fly", "1");
		fly_freeze = stof(substring(name, 4, -1));
	}
	else
	{
		fly_freeze = -1;
		cvar_set("sc_fly", "0");
		cvar_set("sc_view", name);
	}
	if (time >= autoshot_next)
	{
		if (!autoshot_state)
		{
			localcmd(sprintf("screenshot screenshots/%s%s.png\n", autocvar_sc_autoshot_prefix, strreplace("@", "_", name)));
			autoshot_state = 1;
			autoshot_next = time + 0.5;
		}
		else
		{
			autoshot_state = 0;
			autoshot_idx++;
			autoshot_next = time + autocvar_sc_autoshot_delay;
		}
	}
};

void(float width, float height, float notmenu) CSQC_UpdateView =
{
	run_autoshot();
	clearscene();
	setproperty(VF_DRAWENGINESBAR, 0);
	setproperty(VF_DRAWCROSSHAIR, 0);
	if (autocvar_sc_fov > 0)
		setproperty(VF_AFOV, autocvar_sc_fov);

	if (world_ready && director_view())
	{
		setproperty(VF_ORIGIN, fly_org);
		setproperty(VF_ANGLES, fly_ang);
	}
	vector vorg = getproperty(VF_ORIGIN);

	addentities(MASK_ENGINE);
	if (world_ready)
	{
		update_sun(vorg);
		run_swingers();
		run_emitters();
	}
	renderscene();

	if (autocvar_sc_hud && caption != "")
		drawstring([16, height - 24], strcat("^3", caption), '12 12', '1 1 1', 0.8, 0);
};
void() CSQC_Input_Frame = {};
