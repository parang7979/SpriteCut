@tool
extends RefCounted


static func _axis(low: float, high: float, joint: float, radius: float) -> Array[float]:
	var values: Array[float] = [low, high]
	if radius > 0:
		for factor: float in [-1.0, -0.5, 0.0, 0.5, 1.0]:
			var point := joint + factor * radius
			if low < point and point < high and not values.has(point):
				values.append(point)
	values.sort()
	return values


static func bind(mesh: Polygon2D, start: Vector2, end: Vector2, pivot: Vector2,
		bone: NodePath, parent: NodePath, radius: float) -> void:
	var blend := radius if not parent.is_empty() else 0.0
	var xs := _axis(start.x, end.x, pivot.x, blend)
	var ys := _axis(start.y, end.y, pivot.y, blend)
	var last_x := xs.size() - 1
	var last_y := ys.size() - 1
	# Godot's UV editor expects the perimeter first and internal vertices at the end.
	var grid: Array[Vector2i] = []
	for x in last_x:
		grid.append(Vector2i(x, 0))
	for y in last_y:
		grid.append(Vector2i(last_x, y))
	for x in range(last_x, 0, -1):
		grid.append(Vector2i(x, last_y))
	for y in range(last_y, 0, -1):
		grid.append(Vector2i(0, y))
	var perimeter := grid.size()
	for y in range(1, last_y):
		for x in range(1, last_x):
			grid.append(Vector2i(x, y))
	var indices := {}
	var vertices := PackedVector2Array()
	var own := PackedFloat32Array()
	var inherited := PackedFloat32Array()
	for index in grid.size():
		var key := grid[index]
		indices[key] = index
		var vertex := Vector2(xs[key.x], ys[key.y])
		vertices.append(vertex)
		var weight := 0.0
		if blend > 0:
			weight = 0.5 * (1.0 - smoothstep(0.0, blend, pivot.distance_to(vertex)))
		inherited.append(weight)
		own.append(1.0 - weight)
	var triangles: Array[PackedInt32Array] = []
	for y in last_y:
		for x in last_x:
			var key := Vector2i(x, y)
			var a: int = indices[key]
			var b: int = indices[key + Vector2i.RIGHT]
			var c: int = indices[key + Vector2i.ONE]
			var d: int = indices[key + Vector2i.DOWN]
			triangles.append(PackedInt32Array([a, b, c]))
			triangles.append(PackedInt32Array([a, c, d]))
	mesh.polygon = vertices
	mesh.uv = vertices
	mesh.internal_vertex_count = vertices.size() - perimeter
	mesh.polygons = triangles
	mesh.add_bone(bone, own)
	if blend > 0:
		mesh.add_bone(parent, inherited)
