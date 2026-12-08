/*jslint vars: true, plusplus: true, devel: true, nomen: true, regexp: true,
indent: 4, maxerr: 50 */
/*global $, Folder*/
//@include "../js/libs/json.js"

/* All public API function should return JSON! */

app.preferences.savePrefAsBool("General Section", "Show Welcome Screen", false) ;

if(!Array.prototype.indexOf) {
    Array.prototype.indexOf = function ( item ) {
        var index = 0, length = this.length;
        for ( ; index < length; index++ ) {
                  if ( this[index] === item )
                        return index;
        }
        return -1;
        };
}

function sayHello(){
    alert("hello from ExtendScript");
}

function runJsxFile(path){
    /**
     * Execute an external JSX file in current AE session.
     *
     * Args:
     *     path (string): Absolute path to jsx.
     */
    var jsxFile = new File(path);
    if (!jsxFile.exists){
        return _prepareError("JSX file not found: " + path);
    }

    try{
        var result = $.evalFile(jsxFile);
        return _prepareSingleValue(result);
    } catch (error) {
        return _prepareError(
            "Failed to execute JSX file: " + error.toString()
        );
    }
}

function getEnv(variable){
    return $.getenv(variable);
}

function getMetadata(){
    /**
     *  Returns payload in 'Label' field of project's metadata
     *
     **/
    if (ExternalObject.AdobeXMPScript === undefined){
        ExternalObject.AdobeXMPScript =
            new ExternalObject('lib:AdobeXMPScript');
    }

    var proj = app.project;
    var meta = new XMPMeta(app.project.xmpPacket);
    var schemaNS = XMPMeta.getNamespaceURI("xmp");
    var label = "xmp:Label";

    if (meta.doesPropertyExist(schemaNS, label)){
        var prop = meta.getProperty(schemaNS, label);
        return prop.value;
    }

    return _prepareSingleValue([]);

}

function imprint(payload){
    /**
     * Stores payload in 'Label' field of project's metadata
     *
     * Args:
     *     payload (string): json content
     */
    if (ExternalObject.AdobeXMPScript === undefined){
        ExternalObject.AdobeXMPScript =
            new ExternalObject('lib:AdobeXMPScript');
    }

    var proj = app.project;
    var meta = new XMPMeta(app.project.xmpPacket);
    var schemaNS = XMPMeta.getNamespaceURI("xmp");
    var label = "xmp:Label";

    meta.setProperty(schemaNS, label, payload);

    app.project.xmpPacket = meta.serialize();

}


function fileOpen(path){
    /**
     * Opens (project) file on 'path'
     */
    fp = new File(path);
    return _prepareSingleValue(app.open(fp))
}

function getActiveDocumentName(){
    /**
     *   Returns file name of active document
     * */
    var file = app.project.file;

    if (file){
        return _prepareSingleValue(file.name)
    }

    return _prepareError("No file open currently");
}

function getActiveDocumentFullName(){
    /**
     *   Returns absolute path to current project
     * */
    var file = app.project.file;

    if (file){
        var f = new File(file.fullName);
        var path = f.fsName;
        f.close();

        return _prepareSingleValue(path)
    }

    return _prepareError("No file open currently");
}


function addItem(name, item_type){
    /**
     * Adds comp or folder to project items.
     *
     * Could be called when creating publishable instance to prepare
     * composition (and render queue).
     *
     * Args:
     *      name (str): composition name
     *      item_type (str): COMP|FOLDER
     * Returns:
     *      SingleItemValue: eg {"result": VALUE}
     */
    if (item_type == "COMP"){
        // dummy values, will be rewritten later
        item = app.project.items.addComp(name, 1920, 1060, 1, 10, 25);
    }else if (item_type == "FOLDER"){
        item = app.project.items.addFolder(name);
    }else{
        return _prepareError("Only 'COMP' or 'FOLDER' can be created");
    }
    return _prepareSingleValue(item.id);

}

function getItems(comps, folders, footages){
    /**
     * Returns JSON representation of compositions and
     * if 'collectLayers' then layers in comps too.
     *
     * Args:
     *     comps (bool): return selected compositions
     *     folders (bool): return folders
     *     footages (bool): return FootageItem
     * Returns:
     *     (list) of JSON items
     */
    var items = []
    for (i = 1; i <= app.project.items.length; ++i){
        var item = app.project.items[i];
        if (!item){
            continue;
        }
        var ret = _getItem(item, comps, folders, footages);
        if (ret){
            items.push(ret);
        }
    }
    return '[' + items.join() + ']';

}

function selectItems(items){
    /**
     * Select all items from `items`, deselect other.
     *
     * Args:
     *      items (list)
     */
    // AE takes ~8ms per select, only write when the state actually differs
    var wanted = {};
    for (var i = 0; i < items.length; ++i){
        wanted[items[i]] = true;
    }

    var count = app.project.items.length;
    for (var i = 1; i <= count; ++i){
        var item = app.project.items[i];
        if (!item){
            continue;
        }
        var select = wanted[item.id] === true;
        if (item.selected !== select){
            item.selected = select;
        }
    }
}

function getSelectedItems(comps, folders, footages){
    /**
     * Returns list of selected items from Project menu
     *
     * Args:
     *     comps (bool): return selected compositions
     *     folders (bool): return folders
     *     footages (bool): return FootageItem
     * Returns:
     *     (list) of JSON items
     */
    var items = []
    for (i = 0; i < app.project.selection.length; ++i){
        var item = app.project.selection[i];
        if (!item){
            continue;
        }
        var ret = _getItem(item, comps, folders, footages);
        if (ret){
            items.push(ret);
        }
    }
    return '[' + items.join() + ']';
}

function _getItem(item, comps, folders, footages){
    /**
     * Auxiliary function as project items and selections
     * are indexed in different way :/
     * Refactor
     *
     * Returns null when the item type was not asked for, so callers can
     * skip it instead of shipping an empty record over the socket.
     */
    var item_type = '';
    var path = '';
    var containing_comps = [];
    if (item instanceof FolderItem){
        item_type = 'folder';
        if (!folders){
            return null;
        }
    }
    if (item instanceof FootageItem){
        if (!footages){
            return null;
        }
        item_type = 'footage';
        if (item.file){
            path = item.file.fsName;
        }
        // AE re-resolves usedIn on every read, so read it once here
        // instead of inside the loop below
        var used_in = item.usedIn;
        if (used_in){
            for (j = 0; j < used_in.length; ++j){
                containing_comps.push(used_in[j].id);
            }
        }
    }
    if (item instanceof CompItem){
        item_type = 'comp';
        if (!comps){
            return null;
        }
    }

    var item = {"name": item.name,
                "id": item.id,
                "type": item_type,
                "path": path,
                "containing_comps": containing_comps};
    return JSON.stringify(item);
}

function importFile(path, item_name, import_options){
    /**
     * Imports file (image tested for now) as a FootageItem.
     * Creates new composition
     *
     * Args:
     *    path (string): absolute path to image file
     *    item_name (string): label for composition
     * Returns:
     *    JSON {name, id}
     */
    var comp;
    var ret = {};
    try{
        import_options = JSON.parse(import_options);
    } catch (e){
        return _prepareError("Couldn't parse import options " + import_options);
    }

    fp = new File(path);
    if (fp.exists){
        app.beginUndoGroup("Import File");
        try {
            im_opt = new ImportOptions(fp);
            importAsType = import_options["ImportAsType"];

            if ('ImportAsType' in import_options){ // refactor
                if (importAsType.indexOf('COMP') > 0){
                    im_opt.importAs = ImportAsType.COMP;
                }
                if (importAsType.indexOf('FOOTAGE') > 0){
                    im_opt.importAs = ImportAsType.FOOTAGE;
                }
                if (importAsType.indexOf('COMP_CROPPED_LAYERS') > 0){
                    im_opt.importAs = ImportAsType.COMP_CROPPED_LAYERS;
                }
                if (importAsType.indexOf('PROJECT') > 0){
                    im_opt.importAs = ImportAsType.PROJECT;
                }

            }
            if ('sequence' in import_options){
                im_opt.sequence = true;
            }

            comp = app.project.importFile(im_opt);

            if (app.project.selection.length == 2 &&
                app.project.selection[0] instanceof FolderItem){
                 comp.parentFolder = app.project.selection[0]
            }
            if (
                comp instanceof FootageItem
                && comp.mainSource
                && 'fps' in import_options
            ) {
              comp.mainSource.conformFrameRate = import_options['fps'];
            }
            if (comp){
                comp.name = item_name;
                comp.label = 9; // Green
                ret = {"name": comp.name, "id": comp.id}
            }
        } catch (error) {
            return _prepareError(error.toString() + " " + path);
        } finally {
            fp.close();
            app.endUndoGroup();
        }
    }else{
	    return _prepareError("File " + path + " not found.");
    }

    return JSON.stringify(ret);
}

function setLabelColor(comp_id, color_idx){
    /**
     * Set item_id label to 'color_idx' color
     * Args:
     *     item_id (int): item id
     *     color_idx (int): 0-16 index from Label
     */
    var item = app.project.itemByID(comp_id);
    if (item){
        item.label = color_idx;
    }else{
        return _prepareError("There is no composition with "+ comp_id);
    }
}

function replaceItem(item_id, path, item_name){
    /**
     * Replaces loaded file with new file and updates name
     *
     * Args:
     *    item_id (int): id of composition, not a index!
     *    path (string): absolute path to new file
     *    item_name (string): new composition name
     */
    fp = new File(path);
    if (!fp.exists){
        return _prepareError("File " + path + " not found.");
    }
    var item = app.project.itemByID(item_id);
    if (item){
        app.beginUndoGroup("Replace File");
        try{
            if (isFileSequence(item)) {
                item.replaceWithSequence(fp, false);
            }else{
                item.replace(fp);
            }

            item.name = item_name;
        } catch (error) {
            return _prepareError(error.toString() + " " + path);
        } finally {
            fp.close();
            app.endUndoGroup();
        }
    }else{
        return _prepareError("There is no item with "+ item_id);
    }
}

function renameItem(item_id, new_name){
    /**
     * Renames item with 'item_id' to 'new_name'
     *
     * Args:
     *    item_id (int): id to search item
     *    new_name (str)
     */
    var item = app.project.itemByID(item_id);
    if (item){
        item.name = new_name;
    }else{
        return _prepareError("There is no composition with "+ item_id);
    }
}

function deleteItem(item_id){
    /**
     *  Delete any 'item_id'
     *
     *  Not restricted only to comp, it could delete
     *  any item with 'id'
     */
    var item = app.project.itemByID(item_id);
    if (item){
        item.remove();
    }else{
        return _prepareError("There is no composition with "+ item_id);
    }
}

function getCompProperties(comp_id){
    /**
     * Returns information about composition - are that will be
     * rendered.
     *
     * Returns
     *     (dict)
     */
    var comp = app.project.itemByID(comp_id);
    if (!comp){
        return _prepareError("There is no composition with "+ comp_id);
    }

    return JSON.stringify({
        "id": comp.id,
        "name": comp.name,
        "frameStart": comp.displayStartFrame,
        "framesDuration": comp.duration * comp.frameRate,
        "frameRate": comp.frameRate,
        "width": comp.width,
        "height": comp.height,
        "pixelAspect": comp.pixelAspect});
}

function setCompProperties(comp_id, frameStart, framesCount, frameRate,
                           width, height){
    /**
     * Sets work area info from outside (usually from AYON entity attributes)
     */
    var comp = app.project.itemByID(comp_id);
    if (!comp){
        return _prepareError("There is no composition with "+ comp_id);
    }

    app.beginUndoGroup('change comp properties');
        if (frameStart && framesCount && frameRate){
            comp.displayStartFrame = frameStart;
            comp.duration = framesCount / frameRate;
            comp.frameRate = frameRate;
        }
        if (width && height){
            var widthOld = comp.width;
            var widthNew = width;
            var widthDelta = widthNew - widthOld;

            var heightOld = comp.height;
            var heightNew = height;
            var heightDelta = heightNew - heightOld;

            var offset = [widthDelta / 2, heightDelta / 2];

            comp.width = widthNew;
            comp.height = heightNew;

            for (var i = 1, il = comp.numLayers; i <= il; i++) {
                var layer = comp.layer(i);
                var positionProperty = layer.property('ADBE Transform Group').property('ADBE Position');

                if (positionProperty.numKeys > 0) {
                    for (var j = 1, jl = positionProperty.numKeys; j <= jl; j++) {
                        var keyValue = positionProperty.keyValue(j);
                        positionProperty.setValueAtKey(j, keyValue + offset);
                    }
                } else {
                    var positionValue = positionProperty.value;
                    positionProperty.setValue(positionValue + offset);
                }
            }
        }

    app.endUndoGroup();
}

function save(){
    /**
     * Saves current project
     */
    app.project.save();  //TODO path is wrong, File instead
}

function saveAs(path){
    /**
     *   Saves current project as 'path'
     * */
    app.project.save(fp = new File(path));
}

function getRenderInfo(comp_id){
    /***
        Get info from render queue.
        Currently pulls only file name to parse extension and
        if it is sequence in Python
    Args:
        comp_id (int): id of composition
     Return:
        (list) [{file_name:"xx.png", width:00, height:00}]
    **/
    var item = app.project.itemByID(comp_id);
    if (!item){
        return _prepareError("Composition with '" + comp_id + "' wasn't found! Recreate publishable instance(s)")
    }

    var comp_name = item.name;
    var output_metadata = [];
    var original_file_names = [];
    var comp_id_count = 0;
    try{
        // Check the count before re-queuing anything, so a rejected comp
        // keeps its DONE items as they are and Repair can tell them apart.
        var comp_items = _getRenderQueueItems(comp_id);
        if (comp_items.length > 1){
            return _prepareError("There cannot be more items in Render Queue for '" + comp_name + "'!")
        }

        // render_item.duplicate() should create new item on renderQueue
        // BUT it works only sometimes, there are some weird synchronization issue
        // this method will be called always before render, so prepare items here
        // for render to spare the hassle
        for (var i = 0; i < comp_items.length; ++i){
            var render_item = comp_items[i];
            if (render_item.status == RQItemStatus.DONE){
                // AE's duplicate() resets Output Module config to user
                // defaults, _duplicate_with_settings() reapplies it.
                for (var j = 1; j <= render_item.numOutputModules; ++j){
                    original_file_names.push(render_item.outputModule(j).file);
                }
                _duplicate_with_settings(render_item);
            }
        }

        // read the queue again, the duplicate is not always added
        comp_items = _getRenderQueueItems(comp_id);
        comp_id_count = comp_items.length;
        for (var i = 0; i < comp_items.length; ++i){
            var render_item = comp_items[i];
            for (var j = 1; j <= render_item.numOutputModules; ++j){
                var output_module = render_item.outputModule(j);
                if(original_file_names.length > j-1){
                    output_module.file = original_file_names[j-1];
                }

                var file_url = output_module.file.toString();
                output_metadata.push(
                    JSON.stringify({
                        "file_name": file_url,
                        "width": render_item.comp.width,
                        "height": render_item.comp.height
                    })
                );
            }
        }
    } catch (error) {
        return _prepareError("There is no render queue, create one");
    }

    if (comp_id_count > 1){
        return _prepareError("There cannot be more items in Render Queue for '" + comp_name + "'!")
    }

    if (comp_id_count == 0){
        return _prepareError("There is no item in Render Queue for '" + comp_name + "'! Add composition to Render Queue.")
    }

    return '[' + output_metadata.join() + ']';
}

function _outputSetting(settings, names) {
    /**
     * Read a single Output Module setting in an AE version independent way.
     *
     * Newer AE versions return the format options flat next to
     * "Output File Info" (settings["Format"]), while older versions nest
     * them in the "Video Output" group. In newer versions "Video Output"
     * is a plain flag ("true"), not an object, so it must not be indexed.
     *
     * Args:
     *     settings (dict): Result of getSettings(STRING).
     *     names (list): Setting names to try, in order.
     * Returns:
     *     (str): Setting value or empty string.
     */
    for (var i = 0; i < names.length; ++i) {
        var value = settings[names[i]];
        if (value === undefined || value === null || typeof value === "object") {
            continue;
        }
        return String(value);
    }

    var group = settings["Video Output"];
    if (group && typeof group === "object") {
        for (var j = 0; j < names.length; ++j) {
            var nested = group[names[j]];
            if (nested === undefined || nested === null) {
                continue;
            }
            return String(nested);
        }
    }
    return "";
}

function getOutputModuleInfo(comp_id){
    /**
     * Read the Output Module settings of the Render Queue item of `comp_id`.
     *
     * Used by the Validate Output Module plugin to check format, codec and
     * output file name before a render starts. Format and codec are the
     * labels shown in the Output Module dialog, so they are English strings
     * such as "H.264" or "OpenEXR" and can be empty for formats without a
     * codec. The full `settings` object is passed along so a studio can
     * discover the exact keys of its AE version and locale.
     *
     * Args:
     *     comp_id (int): Composition item id.
     * Returns:
     *     (str): JSON list with one record per output module:
     *         index, name, template, file_name, format, codec, settings
     */
    var comp = app.project.itemByID(comp_id);
    if (!comp){
        return _prepareError(
            "Composition with '" + comp_id + "' wasn't found! " +
            "Recreate publishable instance(s)");
    }

    var records = [];
    try{
        var queue = app.project.renderQueue;
        for (var i = 1; i <= queue.numItems; ++i){
            var render_item = queue.item(i);
            if (!render_item.comp || render_item.comp.id != comp_id){
                continue;
            }

            for (var j = 1; j <= render_item.numOutputModules; ++j){
                var om = render_item.outputModule(j);
                var settings = om.getSettings(GetSettingsFormat.STRING);
                records.push(JSON.stringify({
                    "index": j,
                    "name": om.name || "",
                    "template": om.template || "",
                    "file_name": om.file ? om.file.toString() : "",
                    "format": _outputSetting(settings, ["Format"]),
                    "codec": _outputSetting(
                        settings, ["Codec", "Video Codec"]),
                    "settings": settings
                }));
            }
        }
    } catch (error){
        return _prepareError(
            "Cannot read Output Module settings: " + error.toString());
    }

    if (!records.length){
        return _prepareError(
            "There is no Render Queue item for '" + comp.name + "'!");
    }

    return '[' + records.join() + ']';
}

function _fileExtension(file_name){
    /**
     * Return the extension of a file name, without the dot.
     *
     * Args:
     *     file_name (str): File name or path.
     * Returns:
     *     (str): Lower case extension or empty string.
     */
    var name = String(file_name || "");
    var dot = name.lastIndexOf(".");
    if (dot === -1){
        return "";
    }
    return name.substring(dot + 1).toLowerCase();
}

function _alignOutputModuleFormat(render_item, index, extension, codec){
    /**
     * Apply the first Output Module template that writes an extension.
     *
     * After Effects does not allow a script to set the format directly,
     * a template is the only way. The extension a template writes is read
     * back from the output file name, so no label table is needed: studios
     * name the same format 'EXR Sequence' or 'OpenEXR Sequence'.
     *
     * Args:
     *     render_item (RenderQueueItem): Queue item to align.
     *     index (int): Output Module index, starting at 1.
     *     extension (str): Extension to write, empty keeps the current one.
     *     codec (str): Codec to write, empty accepts any codec.
     * Returns:
     *     (object): template, extension, codec and error (empty when fine).
     */
    var wanted_extension = String(extension || "").toLowerCase();
    var om = render_item.outputModule(index);
    var current_extension = _fileExtension(om.file ? om.file.name : "");
    var settings = om.getSettings(GetSettingsFormat.STRING);
    var current_codec = _outputSetting(settings, ["Codec", "Video Codec"]);
    if (!wanted_extension ||
            (current_extension == wanted_extension &&
             (!codec || current_codec == codec))){
        return {"template": "", "extension": current_extension,
                "codec": current_codec, "error": ""};
    }

    var original_template = om.template || "";
    var original_extension = current_extension;
    var names = om.templates || [];
    for (var i = 0; i < names.length; ++i){
        try{
            render_item.outputModule(index).applyTemplate(names[i]);
            var applied = render_item.outputModule(index);
            var applied_extension = _fileExtension(
                applied.file ? applied.file.name : "");
            var applied_codec = _outputSetting(
                applied.getSettings(GetSettingsFormat.STRING),
                ["Codec", "Video Codec"]);
            if (applied_extension == wanted_extension &&
                    (!codec || applied_codec == codec)){
                return {"template": names[i],
                        "extension": applied_extension,
                        "codec": applied_codec, "error": ""};
            }
        } catch (error){
            // try the next template
        }
    }

    // Nothing matched: put back what the artist had.
    var restored = false;
    if (original_template){
        try{
            render_item.outputModule(index).applyTemplate(
                original_template);
            restored = true;
        } catch (restore_error){
            restored = false;
        }
    }
    if (!restored && original_extension){
        for (var k = 0; k < names.length; ++k){
            try{
                render_item.outputModule(index).applyTemplate(names[k]);
                var restored_om = render_item.outputModule(index);
                if (_fileExtension(
                        restored_om.file ? restored_om.file.name : "") ==
                        original_extension){
                    restored = true;
                    break;
                }
            } catch (restore_error){
                // try the next template
            }
        }
    }
    return {
        "template": "",
        "extension": "",
        "codec": "",
        "error": "No Output Module template writes '." +
            wanted_extension + "'."
    };
}

function applyOutputModule(comp_id, index, extension, codec){
    /**
     * Apply the format of an Output Module, without touching its name.
     *
     * A finished item (DONE or STOPPED) cannot be edited, so it is
     * duplicated into a fresh queued item first. This is the first step
     * of the profile application: the file pattern is written afterwards,
     * because the applied format decides the extension.
     *
     * Args:
     *     comp_id (int): Composition item id.
     *     index (int): Output Module index, starting at 1.
     *     extension (str): Extension the Output Module must write.
     *     codec (str): Codec the Output Module must write.
     * Returns:
     *     (str): JSON record with index, extension, format,
     *         template_applied and error.
     */
    var render_item = _getRenderQueueItem(comp_id);
    if (!render_item){
        return _prepareError(
            "There is no item in Render Queue for '" + comp_id + "'!");
    }
    if (render_item.status == RQItemStatus.DONE ||
        render_item.status == RQItemStatus.STOPPED){
        render_item = _duplicate_with_settings(render_item);
    }
    if (index < 1 || index > render_item.numOutputModules){
        return _prepareError(
            "Output Module " + index + " does not exist for '" +
            render_item.comp.name + "'!");
    }

    var alignment = _alignOutputModuleFormat(
        render_item, index, extension, codec);
    var om = render_item.outputModule(index);
    return JSON.stringify({
        "index": index,
        "extension": _fileExtension(om.file ? om.file.name : ""),
        "format": _outputSetting(
            om.getSettings(GetSettingsFormat.STRING), ["Format"]),
        "template_applied": !!alignment.template,
        "error": alignment.error
    });
}

function fixOutputModule(comp_id, index, file_name, template, extension,
        codec){
    /**
     * Repair the Output Module of the Render Queue item of `comp_id`.
     *
     * A finished item (DONE or STOPPED) cannot be edited, so it is
     * duplicated into a fresh queued item first, keeping the settings.
     *
     * The format is aligned by applying the first Output Module template
     * that writes the requested extension. The file name is written last
     * and keeps the output folder, since AYON rewrites it anyway.
     *
     * Args:
     *     comp_id (int): Composition item id.
     *     index (int): Output Module index, starting at 1.
     *     file_name (str): New output file name without folders.
     *     template (str): Output Module template to apply first.
     *     extension (str): Extension the Output Module must write.
     *     codec (str): Codec the Output Module must write.
     * Returns:
     *     (str): JSON record with index, file_name, extension, template
     *         and error when the settings could not be aligned.
     */
    var render_item = _getRenderQueueItem(comp_id);
    if (!render_item){
        return _prepareError(
            "There is no item in Render Queue for '" + comp_id + "'!");
    }
    if (render_item.status == RQItemStatus.DONE ||
        render_item.status == RQItemStatus.STOPPED){
        // AE does not allow settings changes on a finished item.
        render_item = _duplicate_with_settings(render_item);
    }
    if (index < 1 || index > render_item.numOutputModules){
        return _prepareError(
            "Output Module " + index + " does not exist for '" +
            render_item.comp.name + "'!");
    }

    var template_applied = false;
    var template_error = "";
    if (template){
        try{
            render_item.outputModule(index).applyTemplate(template);
            template_applied = true;
        } catch (error){
            template_error = "Output Module template '" + template +
                "' could not be applied: " + error.toString();
        }
    }

    var alignment = _alignOutputModuleFormat(
        render_item, index, extension, codec);
    if (alignment.template){
        template_applied = true;
    }
    if (alignment.error){
        template_error = template_error ?
            template_error + " " + alignment.error : alignment.error;
    }

    var om = render_item.outputModule(index);
    var folder = "";
    try{
        folder = om.file ? om.file.path : "";
    } catch (error){
        folder = "";
    }

    var file_info = {"File Name": file_name};
    if (folder){
        file_info["Base Path"] = folder;
    }
    om.setSettings({"Output File Info": file_info});
    om = render_item.outputModule(index);

    return JSON.stringify({
        "index": index,
        "file_name": om.file ? om.file.toString() : "",
        "extension": _fileExtension(om.file ? om.file.name : ""),
        "template_applied": template_applied,
        "error": template_error
    });
}

function getMissingLayerSources(comp_id){
    /**
     * Report a composition that cannot render, and why.
     *
     * Footage removed from the project leaves the layers behind: After
     * Effects renders them black and no footage item is left for
     * ValidateFootageItems to check. Text, shape, adjustment and null
     * layers legitimately have no source and are skipped.
     *
     * A composition with no layer at all - the artist deleted the only
     * layer, or only cameras and lights are left - renders black too, so
     * it is reported with the 'empty_comp' reason.
     *
     * Only the layers of `comp_id` are inspected, not the layers of the
     * compositions nested inside it.
     *
     * Args:
     *     comp_id (int): Composition item id.
     * Returns:
     *     (str): JSON list of records with layer and reason
     *         (missing_source, footage_missing, file_missing or empty_comp).
     */
    var comp = app.project.itemByID(comp_id);
    if (!comp){
        return _prepareError(
            "Composition with '" + comp_id + "' wasn't found!");
    }
    if (!(comp instanceof CompItem)){
        return _prepareSingleValue([]);
    }

    var problems = [];
    var av_layers = 0;
    for (var i = 1; i <= comp.numLayers; ++i){
        var layer = comp.layer(i);
        try{
            if (!(layer instanceof AVLayer)){
                continue;
            }
            ++av_layers;
            if (layer instanceof TextLayer || layer instanceof ShapeLayer){
                continue;
            }
            if (layer.adjustmentLayer || layer.nullLayer){
                continue;
            }

            var source = layer.source;
            if (!source){
                problems.push({
                    "layer": layer.name,
                    "reason": "missing_source"
                });
                continue;
            }
            if (source.footageMissing){
                problems.push({
                    "layer": layer.name,
                    "reason": "footage_missing"
                });
                continue;
            }

            var main_source = source.mainSource;
            if (main_source && main_source.file &&
                    !main_source.file.exists){
                problems.push({
                    "layer": layer.name,
                    "reason": "file_missing"
                });
            }
        } catch (error){
            // A layer that cannot be inspected is not a missing source.
        }
    }

    if (!av_layers){
        problems.push({"layer": "", "reason": "empty_comp"});
    }

    return _prepareSingleValue(problems);
}

function getAudioUrlForComp(comp_id){
    /**
     * Searches composition for audio layer
     *
     * Only single AVLayer is expected!
     * Used for collecting Audio
     *
     * Layers without a source file, like precomps, are skipped.
     *
     * Args:
     *    comp_id (int): id of composition
     * Return:
     *    (str) with url to audio content, empty if there is none
     */
    var item = app.project.itemByID(comp_id);
    if (item){
        for (var i = 1; i <= item.numLayers; ++i){
            var layer = item.layers[i];
            if (layer instanceof AVLayer && layer.hasAudio &&
                    layer.source instanceof FootageItem &&
                    layer.source.file){
                return _prepareSingleValue(layer.source.file.fsName);
            }
        }
    }else{
        return _prepareError("There is no composition with "+ comp_id);
    }
    return _prepareSingleValue("");
}

function addItemAsLayerToComp(comp_id, item_id, found_comp){
    /**
     * Adds already imported FootageItem ('item_id') as a new
     * layer to composition ('comp_id').
     *
     * Args:
     *  comp_id (int): id of target composition
     *  item_id (int): FootageItem.id
     *  found_comp (CompItem, optional): to limit quering if
     *      comp already found previously
     */
    var comp = found_comp || app.project.itemByID(comp_id);
    if (comp){
        item = app.project.itemByID(item_id);
        if (item){
            comp.layers.add(item);
        }else{
            return _prepareError("There is no item with " + item_id);
        }
    }else{
        return _prepareError("There is no composition with "+ comp_id);
    }
}

function importBackground(comp_id, composition_name, files_to_import){
    /**
     * Imports backgrounds images to existing or new composition.
     *
     * If comp_id is not provided, new composition is created, basic
     * values (width, heights, frameRatio) takes from first imported
     * image.
     *
     * Args:
     *   comp_id (int): id of existing composition (null if new)
     *   composition_name (str): used when new composition
     *   files_to_import (list): list of absolute paths to import and
     *      add as layers
     *
     * Returns:
     *  (str): json representation (id, name, members)
     */
    var comp;
    var folder;
    var imported_ids = [];
    if (comp_id){
        comp = app.project.itemByID(comp_id);
        folder = comp.parentFolder;
    }else{
        if (app.project.selection.length > 1){
            return _prepareError(
                "Too many items selected, select only target composition!");
        }else{
            selected_item = app.project.activeItem;
            if (selected_item instanceof Folder){
                comp = selected_item;
                folder = selected_item;
            }
        }
    }

    if (files_to_import){
        for (i = 0; i < files_to_import.length; ++i){
            item = _importItem(files_to_import[i]);
            if (!item){
                return _prepareError(
                    "No item for " + item_json["id"] +
                    ". Import background failed.")
            }
            if (!comp){
                folder = app.project.items.addFolder(composition_name);
                imported_ids.push(folder.id);
                comp = app.project.items.addComp(composition_name, item.width,
                    item.height, item.pixelAspect,
                    1, 26.7);  // hardcode defaults
                imported_ids.push(comp.id);
                comp.parentFolder = folder;
            }
            imported_ids.push(item.id)
            item.parentFolder = folder;

            addItemAsLayerToComp(comp.id, item.id, comp);
        }
    }
    var item = {"name": comp.name,
                "id": folder.id,
                "members": imported_ids};
    return JSON.stringify(item);
}

function reloadBackground(comp_id, composition_name, files_to_import){
    /**
     * Reloads existing composition.
     *
     * It deletes complete composition with encompassing folder, recreates
     * from scratch via 'importBackground' functionality.
     *
     * Args:
     *   comp_id (int): id of existing composition (null if new)
     *   composition_name (str): used when new composition
     *   files_to_import (list): list of absolute paths to import and
     *      add as layers
     *
     * Returns:
     *  (str): json representation (id, name, members)
     *
     */
    var imported_ids = []; // keep track of members of composition
    comp = app.project.itemByID(comp_id);
    folder = comp.parentFolder;
    if (folder){
        renameItem(folder.id, composition_name);
        imported_ids.push(folder.id);
    }
    if (comp){
        renameItem(comp.id, composition_name);
        imported_ids.push(comp.id);
    }

    var existing_layer_names = [];
    var existing_layer_ids = []; // because ExtendedScript doesnt have keys()
    for (i = 1; i <= folder.items.length; ++i){
        layer = folder.items[i];
        //because comp.layers[i] doesnt have 'id' accessible
        if (layer instanceof CompItem){
            continue;
        }
        existing_layer_names.push(layer.name);
        existing_layer_ids.push(layer.id);
    }

    var new_filenames = [];
    if (files_to_import){
        for (i = 0; i < files_to_import.length; ++i){
            file_name = _get_file_name(files_to_import[i]);
            new_filenames.push(file_name);

            idx = existing_layer_names.indexOf(file_name);
            if (idx >= 0){  // update
                var layer_id = existing_layer_ids[idx];
                replaceItem(layer_id, files_to_import[i], file_name);
                imported_ids.push(layer_id);
            }else{ // new layer
                item = _importItem(files_to_import[i]);
                if (!item){
                    return _prepareError(
                        "No item for " + files_to_import[i] +
                        ". Reload background failed.");
                }
                imported_ids.push(item.id);
                item.parentFolder = folder;
                addItemAsLayerToComp(comp.id, item.id, comp);
            }
        }
    }

    _delete_obsolete_items(folder, new_filenames);

    var item = {"name": comp.name,
                "id": folder.id,
                "members": imported_ids};

    return JSON.stringify(item);
}

function _get_file_name(file_url){
    /**
     * Returns file name without extension from 'file_url'
     *
     * Args:
     *    file_url (str): full absolute url
     * Returns:
     *    (str)
     */
    fp = new File(file_url);
    file_name = fp.name.substring(0, fp.name.lastIndexOf("."));
    return file_name;
}

function _delete_obsolete_items(folder, new_filenames){
    /***
     * Goes through 'folder' and removes layers not in new
     * background
     *
     * Args:
     *   folder (FolderItem)
     *   new_filenames (array): list of layer names in new bg
     */
    // remove items in old, but not in new
    delete_ids = []
    for (i = 1; i <= folder.items.length; ++i){
        layer = folder.items[i];
        //because comp.layers[i] doesnt have 'id' accessible
        if (layer instanceof CompItem){
            continue;
        }
        if (new_filenames.indexOf(layer.name) < 0){
            delete_ids.push(layer.id);
        }
    }
    for (i = 0; i < delete_ids.length; ++i){
        deleteItem(delete_ids[i]);
    }
}

function _importItem(file_url){
    /**
     * Imports 'file_url' as new FootageItem
     *
     * Args:
     *    file_url (str): file url with content
     * Returns:
     *    (FootageItem)
     */
    file_name = _get_file_name(file_url);

    //importFile prepared previously to return json
    item_json = importFile(file_url, file_name, JSON.stringify({"ImportAsType":"FOOTAGE"}));
    item_json = JSON.parse(item_json);
    item = app.project.itemByID(item_json["id"]);

    return item;
}

function isFileSequence (item){
    /**
     * Check that item is a recognizable sequence
     */
    if (item instanceof FootageItem && item.mainSource instanceof FileSource && !(item.mainSource.isStill) && item.hasVideo){
        var extname = item.mainSource.file.fsName.split('.').pop();

        return extname.match(new RegExp("(ai|bmp|bw|cin|cr2|crw|dcr|dng|dib|dpx|eps|erf|exr|gif|hdr|ico|icb|iff|jpe|jpeg|jpg|mos|mrw|nef|orf|pbm|pef|pct|pcx|pdf|pic|pict|png|ps|psd|pxr|raf|raw|rgb|rgbe|rla|rle|rpf|sgi|srf|tdi|tga|tif|tiff|vda|vst|x3f|xyze)", "i")) !== null;
    }

    return false;
}

function _getComp(comp_id) {
    /**
     * Return composition item by id.
     *
     * Args:
     *    comp_id (int): Project item id of composition.
     * Returns:
     *    (CompItem|undefined): Matching composition or undefined.
     */
    var comp = app.project.itemByID(comp_id);
    if (!(comp && (comp instanceof CompItem))) {
        return undefined;
    }
    return comp;
}

function _getRenderQueueItem(comp_id) {
    /**
     * Return render queue item for a composition id.
     *
     * Args:
     *    comp_id (int): Project item id of composition.
     * Returns:
     *    (RenderQueueItem|undefined): Matching render queue item or undefined.
     */
    if (!_getComp(comp_id))
        return undefined;

    for (i = 1; i <= app.project.renderQueue.numItems; ++i) {
        var renderQueueItem = app.project.renderQueue.item(i);
        if (renderQueueItem.comp && renderQueueItem.comp.id == comp_id) {
            return renderQueueItem;
        }
    }
    return undefined;
}

function _getRenderQueueItems(comp_id) {
    /**
     * Return all render queue items for a composition id.
     *
     * The list is a snapshot, so callers can duplicate or remove items
     * without the queue indexes shifting under them.
     *
     * Args:
     *    comp_id (int): Project item id of composition.
     * Returns:
     *    (Array): Matching RenderQueueItems, in queue order.
     */
    var items = [];
    var renderQueue = app.project.renderQueue;
    for (var i = 1; i <= renderQueue.numItems; ++i) {
        var renderQueueItem = renderQueue.item(i);
        if (renderQueueItem.comp && renderQueueItem.comp.id == comp_id) {
            items.push(renderQueueItem);
        }
    }
    return items;
}

function removeCompFromRenderQueue(comp_id) {
    /**
     * Remove a composition from render queue if present.
     *
     * Args:
     *    comp_id (int): Project item id of composition.
     * Returns:
     *    (str): Prepared JSON response with boolean result.
     */
    var renderQueueItem = _getRenderQueueItem(comp_id)
    if (renderQueueItem) {
        renderQueueItem.remove();
        return _prepareSingleValue(true);
    }
    return _prepareSingleValue(false);
}

function removeDuplicateRenderQueueItems(comp_id) {
    /**
     * Keep a single render queue item for a composition, remove the rest.
     *
     * Keeps the last item whose output can still be edited, see
     * _canEditOutput(). The kept item may be one AYON never configured, so
     * its output folder and file name are set the same way as when the comp
     * is first added to the queue.
     *
     * If no item can be edited, keeps the last DONE item as it is, since
     * render() and getRenderInfo() re-queue DONE items and nothing re-queues
     * stopped ones. Only when every item is stopped is the last one kept.
     *
     * Args:
     *    comp_id (int): Project item id of composition.
     * Returns:
     *    (str): Prepared JSON response with the number of removed items.
     */
    if (!_getComp(comp_id)) {
        return _prepareError("Composition with '" + comp_id + "' wasn't found!");
    }
    var items = _getRenderQueueItems(comp_id);
    if (items.length == 0) {
        return _prepareSingleValue(0);
    }

    var keep = null;
    var lastDone = null;
    for (var i = items.length - 1; i >= 0; --i) {
        if (_canEditOutput(items[i])) {
            keep = items[i];
            break;
        }
        if (!lastDone && items[i].status == RQItemStatus.DONE) {
            lastDone = items[i];
        }
    }
    keep = keep || lastDone || items[items.length - 1];

    var removed = 0;
    app.beginUndoGroup("Remove Duplicate Render Queue Items");
    try {
        for (var i = 0; i < items.length; ++i) {
            if (items[i] !== keep) {
                items[i].remove();
                removed += 1;
            }
        }
        if (_canEditOutput(keep)) {
            _setOutputPath(comp_id);
        }
    } finally {
        app.endUndoGroup();
    }
    return _prepareSingleValue(removed);
}

function _canEditOutput(renderQueueItem) {
    /**
     * Whether AE lets a script change this item's Output Module.
     *
     * AE refuses while the item is rendering, stopped or done.
     *
     * Args:
     *    renderQueueItem (RenderQueueItem): Item to check.
     * Returns:
     *    (bool): True when the item is queued, unqueued or needs output.
     */
    var status = renderQueueItem.status;
    return (
        status == RQItemStatus.QUEUED ||
        status == RQItemStatus.UNQUEUED ||
        status == RQItemStatus.NEEDS_OUTPUT
    );
}

function _setOutputPath(comp_id, path) {
    /**
     * Set output directory and file name for all output modules of a comp.
     *
     * Uses render queue item for `comp_id` and updates each output module with:
     * - `Base Path`: `path` if provided, otherwise `<project_path>/output`
     * - `File Name`: decoded composition name
     *
     * Args:
     *    comp_id (int): Project item id of composition.
     *    path (str|undefined): Target output folder path.
     * Returns:
     *    (str): Prepared JSON response with boolean result.
     */
    var renderQueueItem = _getRenderQueueItem(comp_id)
    var compName = renderQueueItem.comp.name;
    var basePath;
    if (path) {
        basePath = path;
    } else if (app.project && app.project.file && app.project.file.path) {
        basePath = "".concat(app.project.file.path, "/", "output");
    } else {
        // Fallback for unsaved projects: use a safe, writable location
        basePath = "".concat(Folder.myDocuments.fsName, "/", "output");
    }

    for (i = 1; i <= renderQueueItem.numOutputModules; ++i) {
        var om = renderQueueItem.outputModule(i);
        var fileName = File.decode(compName);
        var outputPath = new Folder(basePath);
        if (!outputPath.exists) {
            outputPath.create();
        }
        var localizedPath = outputPath.fsName;

        var new_data = {
            "Output File Info": {
                "Base Path": localizedPath,
                "File Name": fileName
            }
        };

        om.setSettings(new_data);
    }
    return _prepareSingleValue(true);
}

function addCompToRenderQueue(comp_id, output_path) {
    /**
     * Add composition to render queue if not already queued.
     *
     * Args:
     *    comp_id (int): Project item id of composition.
     *    output_path (str|undefined): Target output folder path.
     * Returns:
     *    (str): Prepared JSON response with boolean result.
     */
    var renderQueueItem = _getRenderQueueItem(comp_id)
    if (renderQueueItem) {
        return _prepareSingleValue(true);
    }
    comp = _getComp(comp_id)
    if (comp && app.project.renderQueue.items.add(comp)) {
        _setOutputPath(comp_id, output_path);
        return _prepareSingleValue(true);
    }
    return _prepareSingleValue(false);
}

function render(target_folder, comp_id) {
    var out_dir = new Folder(target_folder);
    var out_dir = out_dir.fsName;
    // Snapshot the queue first: re-queuing a DONE item removes it and
    // appends a copy, which shifts the index of every item after it.
    var renderQueue = app.project.renderQueue;
    var queue_items = [];
    for (var i = 1; i <= renderQueue.numItems; ++i){
        queue_items.push(renderQueue.item(i));
    }
    var rendered = [];
    for (var i = 0; i < queue_items.length; ++i){
        var render_item = queue_items[i];
        var composition = render_item.comp;
        if (composition.id == comp_id){
            if (render_item.status == RQItemStatus.DONE){
                // see getRenderInfo(), the copy keeps the Output Module settings
                render_item = _duplicate_with_settings(render_item);
            }

            render_item.render = true;

            var om1 = render_item.outputModule(1);
            var file_name = File.decode( om1.file.name ).replace(/\u2117 ?/g, '');

            var targetFolder = new Folder(target_folder);
            if (!targetFolder.exists) {
                targetFolder.create();
            }

            rendered.push({
                "item": render_item,
                "file_info": om1.getSettings(
                    GetSettingsFormat.STRING_SETTABLE)["Output File Info"]
            });
            om1.file = new File(targetFolder.fsName + '/' + file_name);
        }else{
            if (render_item.status != RQItemStatus.DONE){
                render_item.render = false;
            }
        }

    }
    app.beginSuppressDialogs();
    try {
        app.project.renderQueue.render();
    } finally {
        app.endSuppressDialogs(false);

        // Point the output back to where it was before the render. A done
        // or stopped item cannot be edited, so re-queue it first. Restore
        // with setSettings, assigning a File drops non-ASCII characters.
        for (var i = 0; i < rendered.length; ++i){
            var item = rendered[i].item;
            if (!_canEditOutput(item)){
                item = _duplicate_with_settings(item);
            }
            item.outputModule(1).setSettings(
                {"Output File Info": rendered[i].file_info});
        }
    }
}

function getRenderQueueComps() {
    /**
     * Return compositions currently present in the render queue.
     *
     * Queue items whose composition was deleted from the project are
     * skipped, so every record maps to a live CompItem.
     *
     * Returns:
     *    (str): JSON list of {name, id, type} records.
     */
    var items = [];
    // Each DOM hop is a host call, so hoist the collection and its count
    // out of the loop and read every item's comp only once.
    var renderQueue = app.project.renderQueue;
    var total = renderQueue.numItems;
    for (var i = 1; i <= total; ++i) {
        var renderQueueItem = renderQueue.item(i);
        if (!renderQueueItem) {
            continue;
        }
        var comp = renderQueueItem.comp;
        if (!comp) {
            continue;
        }
        items.push(JSON.stringify({
            "name": comp.name,
            "id": comp.id,
            "type": "comp"
        }));
    }
    return '[' + items.join() + ']';
}

function close(){
    app.project.close(CloseOptions.DO_NOT_SAVE_CHANGES);
    app.quit();
}

function getAppVersion(){
    return _prepareSingleValue(app.version);
}

function printMsg(msg){
    alert(msg);
}

function addPlaceholder(name, width, height, fps, duration){
    /** Add AE PlaceholderItem to Project list.
     *
     * PlaceholderItem chosen as it doesn't require existing file and
     * might potentially allow nice functionality in the future.
     *
     */
    app.beginUndoGroup('change comp properties');
    try{
        item = app.project.importPlaceholder(name, width, height,
                                             fps, duration);

        return _prepareSingleValue(item.id);
    }catch (error) {
        writeLn(_prepareError("Cannot add placeholder " + error.toString()));
    }finally{
        app.endUndoGroup();
    }
}

function addItemInstead(placeholder_item_id, item_id){
    /** Add new loaded item in place of load placeholder.
     *
     * Each placeholder could be placed multiple times into multiple
     * composition. This loops through all compositions and
     * places loaded item under placeholder.
     * Placeholder item gets deleted later separately according
     * to configuration in Settings.
     *
     * Args:
     *      placeholder_item_id (int)
     *      item_id (int)
    */
    var item = app.project.itemByID(item_id);
    if (!item){
        return _prepareError("There is no item with "+ item_id);
    }

    app.beginUndoGroup('Add loaded items');
    // Separate counters: `var` is function-scoped in ExtendScript, so one
    // shared `i` made the comp loop skip or revisit comps.
    for (var item_idx = 1; item_idx <= app.project.items.length; ++item_idx){
        var comp = app.project.items[item_idx];
        if (!(comp instanceof CompItem)){
            continue
        }

        var layer_idx = 1;
        while (layer_idx <= comp.numLayers) {
            var layer = comp.layer(layer_idx);
            var layer_source = layer.source;
            if (layer_source && layer_source.id == placeholder_item_id){
                var new_layer = comp.layers.add(item);
                new_layer.moveAfter(layer);
                // copy all(?) properties to new layer
                layer.property("ADBE Transform Group").copyToComp(new_layer);
                layer_idx = layer_idx + 1;
            }
            layer_idx = layer_idx + 1;
        }
    }
    app.endUndoGroup();
}

function _duplicate_with_settings(render_item) {
    /**
     * Duplicate a render queue item while preserving Output Module settings.
     *
     * AE's duplicate() resets Output Module config to user defaults, so
     * the settings are read with getSettings() before and reapplied with
     * setSettings() after.
     *
     * Args:
     *     render_item (RenderQueueItem): The render queue item to duplicate.
     * Returns:
     *     (RenderQueueItem): The new duplicated render queue item.
     */
    var stored_om_settings = [];
    for (var j = 1; j <= render_item.numOutputModules; ++j) {
        var om = render_item.outputModule(j);
        // Grab the full settings state
        stored_om_settings.push(
            om.getSettings(GetSettingsFormat.STRING_SETTABLE)
        );
    }

    var new_item = render_item.duplicate();
    render_item.remove();

    for (var j = 1; j <= new_item.numOutputModules; ++j) {
        var new_om = new_item.outputModule(j);
        // Apply the exact settings state directly
        new_om.setSettings(stored_om_settings[j - 1]);
    }
    return new_item;
}

function _prepareSingleValue(value){
    return JSON.stringify({"result": value})
}
function _prepareError(error_msg){
    return JSON.stringify({"error": error_msg})
}