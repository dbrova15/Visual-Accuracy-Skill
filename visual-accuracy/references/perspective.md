# Perspective

Identify projection and view separately. For one-, two-, or three-point perspective, extend long independent edges that should share a world direction. Check their convergence, shared horizon for level horizontal directions, vertical behavior with camera pitch, foreshortening and relative depth. Vanishing points may be outside the frame. Compare like sizes on the same ground plane and account for lens distortion and camera roll.

Orthographic projection keeps parallel edge families parallel and scale independent of camera distance. Isometric views give three axes equal foreshortening; dimetric views match two. Establish axes from the target profile, since some pixel-art pipelines use a dimetric grid called “isometric.” Front, side, top-down and three-quarter describe orientation and can use different projections. For asset sets record projection, elevation, azimuth, roll, scale and anchor when specified. Verify overlap and cross-asset scale against the same baseline.

Sources: [Physically Based Rendering, Projective Camera Models](https://pbr-book.org/4ed/Cameras_and_Film/Projective_Camera_Models), [Blender Manual, Cameras](https://docs.blender.org/manual/en/latest/render/cameras.html?highlight=lens+type).
