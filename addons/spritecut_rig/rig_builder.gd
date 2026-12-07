@tool
extends RefCounted

const Surface = preload("surface.gd")
var problem := ""


func build(path: String, data: Dictionary, direction: String, radius := 0.0) -> PackedScene:
	problem = ""
	var root := Node2D.new()
	root.name = "SpriteCutRig"
	root.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	var packed := PackedScene.new()
	if _populate(root, path, data, direction, radius):
		if packed.pack(root) != OK:
			problem = "Could not pack the generated rig."
	root.free()
	return packed if problem.is_empty() else null


func _fail(reason: String) -> bool:
	problem = reason
	return false


func _numbers(value: Variant, count: int) -> bool:
	if not value is Array or value.size() != count:
		return false
	for number in value:
		if typeof(number) not in [TYPE_FLOAT, TYPE_INT] or not is_finite(number):
			return false
	return true


func _attach(root: Node, parent: Node, child: Node, label: String) -> void:
	child.name = label
	parent.add_child(child)
	child.owner = root


func _texture(directory: String, file: Variant, size: Vector2) -> Texture2D:
	if not file is String or file.is_empty() or file.is_absolute_path():
		_fail("Expected a relative texture path in the parts index.")
		return null
	var path := directory.path_join(file).simplify_path()
	if not path.begins_with(directory.trim_suffix("/") + "/") or not ResourceLoader.exists(path, "Texture2D"):
		_fail("Missing imported part texture: " + path)
		return null
	var texture := load(path) as Texture2D
	if not texture or texture.get_size() != size:
		_fail("Texture must match the registered cell size: " + path)
		return null
	return texture


func _populate(root: Node2D, path: String, data: Dictionary, direction: String, radius: float) -> bool:
	var ground = data.get("pivot", [0, 0])
	if data.get("version") != 1 or not _numbers(data.get("cell"), 2) or not _numbers(ground, 2):
		return _fail("Expected a version 1 index with a cell size and valid coordinates.")
	if not data.get("parts") is Array or not data.get("views") is Dictionary:
		return _fail("Missing part declarations or views.")
	var view = data.views.get(direction)
	if not view is Dictionary or not view.get("parts") is Dictionary:
		return _fail("Missing parts for view " + direction)
	var size := Vector2(data.cell[0], data.cell[1])
	var parents := {}
	var pivots := {}
	var ids: Array[String] = []
	for declaration in data.parts:
		if not declaration is Dictionary:
			return _fail("Expected a part declaration.")
		var id = declaration.get("id")
		if not id is String or not id.is_valid_ascii_identifier() or id in parents:
			return _fail("Invalid or duplicate part ID: " + str(id))
		parents[id] = declaration.get("parent")
		var part = view.parts.get(id)
		if not part is Dictionary:
			return _fail("Missing part record: " + id)
		if not part.has("file") and part.get("visibility") in ["hidden", "unreviewed"]:
			continue
		if not _numbers(part.get("pivot"), 2) or not _numbers(part.get("bounds"), 4) or not _numbers([part.get("order")], 1):
			return _fail("Missing or invalid pivot, bounds or order for " + id)
		ids.append(id)
		pivots[id] = Vector2(part.pivot[0], part.pivot[1])
	if ids.is_empty():
		return _fail("This view has no drawable parts.")
	# Resolve the nearest registered ancestor even when an intermediate part is hidden.
	var ancestors := {}
	for id in parents:
		var parent = parents[id]
		var seen := {id: true}
		ancestors[id] = null
		while parent != null:
			if parent not in parents or parent in seen:
				return _fail("Unknown or cyclic parent for " + str(id))
			if ancestors[id] == null and parent in pivots:
				ancestors[id] = parent
			seen[parent] = true
			parent = parents[parent]
	var cell := Node2D.new()
	_attach(root, root, cell, "Cell")
	cell.position = -Vector2(ground[0], ground[1])
	var skeleton := Skeleton2D.new()
	_attach(root, cell, skeleton, "Skeleton2D")
	var art := Node2D.new()
	_attach(root, cell, art, "Artwork")
	var bones := {}
	for id in ids:
		# Input declaration order is also the tie-breaker for drawing, not a bone ordering.
		var chain: Array[String] = []
		var next = id
		while next != null and next not in bones:
			chain.append(next)
			next = ancestors[next]
		chain.reverse()
		for key in chain:
			var parent = ancestors[key]
			var bone := Bone2D.new()
			_attach(root, bones.get(parent, skeleton), bone, key)
			bone.position = pivots[key] - pivots.get(parent, Vector2.ZERO)
			bone.rest = bone.transform
			bone.set_autocalculate_length_and_angle(false)
			bone.length = 4
			if parent != null and bones[parent].get_child_count() == 1 and bone.position.length() > 0:
				bones[parent].length = bone.position.length()
				bones[parent].bone_angle = bone.position.angle()
			bones[key] = bone
	var directory := path.get_base_dir()
	if view.get("remainder_pixels", 0) > 0:
		var texture := _texture(directory, view.get("remainder"), size)
		if not texture:
			return false
		var remainder := Sprite2D.new()
		_attach(root, art, remainder, "Remainder")
		remainder.centered = false
		remainder.texture = texture
	# Sort by order then declaration position without using the limited CanvasItem z range.
	var layers: Array = []
	for i in ids.size():
		layers.append([view.parts[ids[i]].order, i])
	layers.sort()
	for layer in layers:
		var id := ids[int(layer[1])]
		var part: Dictionary = view.parts[id]
		var texture := _texture(directory, part.get("file"), size)
		if not texture:
			return false
		var box: Array = part.bounds
		var start := Vector2(box[0], box[1])
		var end := Vector2(box[2], box[3])
		if start.x < 0 or start.y < 0 or end.x > size.x or end.y > size.y or end.x <= start.x or end.y <= start.y:
			return _fail("Invalid part bounds for " + id)
		var mesh := Polygon2D.new()
		_attach(root, art, mesh, id)
		mesh.texture = texture
		mesh.skeleton = mesh.get_path_to(skeleton)
		var bone_path := skeleton.get_path_to(bones[id])
		var parent_path := NodePath()
		if ancestors[id] != null:
			parent_path = skeleton.get_path_to(bones[ancestors[id]])
		Surface.bind(mesh, start, end, pivots[id], bone_path, parent_path, radius)
	var player := AnimationPlayer.new()
	_attach(root, root, player, "AnimationPlayer")
	player.add_animation_library("", AnimationLibrary.new())
	return true
