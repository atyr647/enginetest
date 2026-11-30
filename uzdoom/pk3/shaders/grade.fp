// Cinematic grade (disabled in retro mode).
void main()
{
	vec2 uv = TexCoord;
	vec3 orig = texture(InputTexture, uv).rgb;
	if (retro > 0.5 || grade <= 0.0)
	{
		FragColor = vec4(orig, 1.0);
		return;
	}
	vec2 d = uv - 0.5;
	float r2 = dot(d, d);
	vec3 c = orig;
	c.r = texture(InputTexture, uv - d * 0.0035).r;
	c.b = texture(InputTexture, uv + d * 0.0035).b;
	float l = dot(c, vec3(0.299, 0.587, 0.114));
	vec3 shadowTint = vec3(0.90, 0.96, 1.12);
	vec3 highTint = vec3(1.08, 1.00, 0.88);
	c *= mix(shadowTint, highTint, smoothstep(0.05, 0.75, l));
	c = clamp(c, 0.0, 1.0);
	c = mix(c, c * c * (3.0 - 2.0 * c), 0.30);
	l = dot(c, vec3(0.299, 0.587, 0.114));
	c = mix(vec3(l), c, 1.10);
	c *= 1.0 - r2 * 0.85;
	float n = fract(sin(dot(uv * vec2(12.9898, 78.233) + vec2(InputTime * 0.37, InputTime * 0.11), vec2(1.0, 1.0))) * 43758.5453);
	c += (n - 0.5) * 0.022;
	FragColor = vec4(mix(orig, c, clamp(grade, 0.0, 1.0)), 1.0);
}
