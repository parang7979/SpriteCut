extends SceneTree


func _initialize() -> void:
	_verify.call_deferred()


func _verify() -> void:
	for radius: int in [0, 2]:
		var rig: Node2D = load("res://rig%d.tscn" % radius).instantiate()
		root.add_child(rig)
		await process_frame
		var skeleton: Skeleton2D = rig.get_node("Cell/Skeleton2D")
		var tip: Bone2D = skeleton.get_node("base/tip")
		var art := rig.get_node("Cell/Artwork")
		var mesh: Polygon2D = art.get_node("tip")
		var pivot := Vector2(3.5, 2)
		if skeleton.get_bone_count() != 2 or tip.get_skeleton_rest().origin != pivot:
			quit(1)
			return
		if tip.global_position != pivot - Vector2(4, 7) or mesh.get_node(mesh.skeleton) != skeleton:
			quit(1)
			return
		if art.get_child(0).name != &"Remainder" or art.get_child(1) != mesh:
			quit(1)
			return
		if not rig.has_node("AnimationPlayer") or mesh.get_bone_path(0) != skeleton.get_path_to(tip):
			quit(1)
			return
		var soft := radius > 0
		if mesh.get_bone_count() != (2 if soft else 1) or mesh.uv != mesh.polygon:
			quit(1)
			return
		var pivot_weight := 0.0
		for i in mesh.polygon.size():
			var own := mesh.get_bone_weights(0)[i]
			var parent := mesh.get_bone_weights(1)[i] if soft else 0.0
			if not is_equal_approx(own + parent, 1.0):
				quit(1)
				return
			if mesh.polygon[i] == pivot:
				pivot_weight = parent
		if soft and (pivot_weight != 0.5 or mesh.internal_vertex_count < 1):
			quit(1)
			return
		var player: AnimationPlayer = rig.get_node("AnimationPlayer")
		var motion := Animation.new()
		var track := motion.add_track(Animation.TYPE_VALUE)
		motion.track_set_path(track, NodePath("Cell/Skeleton2D/base:rotation"))
		motion.track_insert_key(track, 0.0, 0.0)
		motion.track_insert_key(track, 1.0, PI / 2)
		player.get_animation_library("").add_animation("bend", motion)
		player.play("bend")
		player.seek(1.0, true)
		var base: Bone2D = tip.get_parent()
		var target := base.global_position + tip.position.rotated(PI / 2)
		if not tip.global_position.is_equal_approx(target):
			quit(1)
			return
		rig.free()
	quit()
