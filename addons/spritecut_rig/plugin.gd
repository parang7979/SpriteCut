@tool
extends EditorPlugin

const Builder = preload("rig_builder.gd")
const MENU := "Build SpriteCut Rig…"
var source: EditorFileDialog
var destination: EditorFileDialog
var settings: ConfirmationDialog
var message: AcceptDialog
var direction: OptionButton
var blend: SpinBox
var index_path := ""
var index: Dictionary


func _enter_tree() -> void:
	add_tool_menu_item(MENU, _open_source)


func _create_dialogs() -> void:
	source = EditorFileDialog.new()
	destination = EditorFileDialog.new()
	settings = ConfirmationDialog.new()
	message = AcceptDialog.new()
	direction = OptionButton.new()
	blend = SpinBox.new()
	for dialog in [source, destination, settings, message]:
		add_child(dialog)
	source.file_mode = EditorFileDialog.FILE_MODE_OPEN_FILE
	source.add_filter("*.json", "SpriteCut parts index")
	source.title = "Open SpriteCut parts index"
	source.file_selected.connect(_select_index)
	destination.file_mode = EditorFileDialog.FILE_MODE_SAVE_FILE
	destination.add_filter("*.tscn", "Godot scene")
	destination.title = "Save a new rig scene"
	destination.file_selected.connect(_save)
	settings.title = "Build SpriteCut rig"
	settings.ok_button_text = "Choose scene path…"
	var fields := VBoxContainer.new()
	settings.add_child(fields)
	for field in [["Source view", direction], ["Parent blend radius (cell pixels)", blend]]:
		var label := Label.new()
		label.text = field[0]
		fields.add_child(label)
		fields.add_child(field[1])
	blend.min_value = 0
	blend.allow_greater = true
	blend.step = 0.5
	settings.confirmed.connect(_choose_destination)
	message.title = "SpriteCut Rig"


func _exit_tree() -> void:
	remove_tool_menu_item(MENU)


func _open_source() -> void:
	if not source:
		_create_dialogs()
	source.popup_file_dialog()


func _select_index(path: String) -> void:
	source.hide()
	var data = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not data is Dictionary or data.get("version") != 1 or not data.get("parts") is Array or not data.get("views") is Dictionary or data.views.is_empty():
		_error("Select a version 1 SpriteCut parts index.json.")
		return
	index = data
	index_path = path
	direction.clear()
	for view in index.views:
		direction.add_item(view)
	settings.popup_centered(Vector2i(350, 150))


func _choose_destination() -> void:
	settings.hide()
	destination.current_dir = index_path.get_base_dir()
	destination.current_file = direction.get_item_text(direction.selected) + "_rig.tscn"
	destination.popup_file_dialog()


func _save(path: String) -> void:
	destination.hide()
	if FileAccess.file_exists(path):
		_error("This scene already exists. Choose a new name to preserve its edits.")
		return
	var builder := Builder.new()
	var scene := builder.build(index_path, index, direction.get_item_text(direction.selected), blend.value)
	if not scene:
		_error(builder.problem)
		return
	var result := ResourceSaver.save(scene, path)
	if result != OK:
		_error("Could not save %s (%s)." % [path, error_string(result)])
		return
	EditorInterface.get_resource_filesystem().update_file(path)
	EditorInterface.open_scene_from_path(path)


func _error(reason: String) -> void:
	message.dialog_text = reason
	message.popup_centered()
