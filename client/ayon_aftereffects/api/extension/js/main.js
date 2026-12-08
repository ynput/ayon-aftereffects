/*jslint vars: true, plusplus: true, devel: true, nomen: true, regexp: true,
indent: 4, maxerr: 50 */
/*global $, window, location, CSInterface, SystemPath, themeManager*/


var csInterface = new CSInterface();

// Signal to the startup JSX that the panel loaded successfully.
// open_ayon_panel.jsx resets this flag to false at the start of each
// launch, then polls until it sees true (workspace restored the panel)
// or times out and opens the panel via executeCommand.
csInterface.evalScript('app.preferences.savePrefAsBool("AYON", "panelOpen", true)');

log.warn("script start");

WSRPC.DEBUG = false;
WSRPC.TRACE = false;

// get websocket server url from environment value
async function startUp(url){
    promis = runEvalScript("getEnv('" + url + "')");

    var res = await promis;
    log.warn("res: " + res);

    promis = runEvalScript("getEnv('AYON_DEBUG')");
    var debug = await promis;
    log.warn("debug: " + debug);
    if (debug && debug.toString() == '3'){
        WSRPC.DEBUG = true;
        WSRPC.TRACE = true;
    }

    // hide "Version Up Workfile" button unless enabled in AYON core settings
    promis = runEvalScript("getEnv('AYON_VERSION_UP_WORKFILE')");
    var version_up = await promis;
    if (!version_up || version_up.toString() != 'true'){
        $("#version-up-workfile-button").hide();
    }

    // run rest only after resolved promise
    main(res);
}

function get_extension_version(){
    /** Returns version number from extension manifest.xml **/
    log.debug("get_extension_version")
    var path = csInterface.getSystemPath(SystemPath.EXTENSION);
    log.debug("extension path " + path);

    var result = window.cep.fs.readFile(path + "/CSXS/manifest.xml");
    var version = undefined;
    if(result.err === 0){
        if (window.DOMParser) {
            const parser = new DOMParser();
            const xmlDoc = parser.parseFromString(result.data.toString(),
                                                  'text/xml');
            const children = xmlDoc.children;

            for (let i = 0; i <= children.length; i++) {
                if (children[i] &&
                children[i].getAttribute('ExtensionBundleVersion')) {
                    version =
                        children[i].getAttribute('ExtensionBundleVersion');
                }
            }
        }
    }
    return '{"result":"' + version + '"}'
}

function main(websocket_url){
    // creates connection to 'websocket_url', registers routes
    var default_url = 'ws://localhost:8099/ws/';

    if  (websocket_url == ''){
         websocket_url = default_url;
    }
    RPC = new WSRPC(websocket_url, 5000); // spin connection

    RPC.connect();

    log.warn("connected");

    RPC.call('AfterEffects.ping').then(function (data) {
        log.warn('Result for calling server route "ping": ', data);
    }, function (error) {
        log.warn(error);
    });

    RPC.addRoute('AfterEffects.open', function (data) {
        log.warn('Server called client route "open":', data);
        var escapedPath = EscapeStringForJSX(data.path);
        return runEvalScript("fileOpen('" + escapedPath +"')")
            .then(function(result){
                log.warn("open: " + result);
                return result;
            });
    });
    
    RPC.addRoute('AfterEffects.run_jsx_file', function (data) {
        log.warn('Server called client route "run_jsx_file":', data);
        var escapedPath = EscapeStringForJSX(data.path);
        return runEvalScript("runJsxFile('" + escapedPath + "')")
            .then(function(result){
                log.warn("run_jsx_file: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_metadata', function (data) {
        log.warn('Server called client route "get_metadata":', data);
        return runEvalScript("getMetadata()")
            .then(function(result){
                log.warn("getMetadata: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_active_document_name', function (data) {
        log.warn('Server called client route ' +
            '"get_active_document_name":', data);
        return runEvalScript("getActiveDocumentName()")
            .then(function(result){
                log.warn("get_active_document_name: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_active_document_full_name', function (data){
        log.warn('Server called client route ' +
            '"get_active_document_full_name":', data);
        return runEvalScript("getActiveDocumentFullName()")
            .then(function(result){
                log.warn("get_active_document_full_name: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.add_item', function (data) {
        log.warn('Server called client route "add_item":', data);
        var escapedName = EscapeStringForJSX(data.name);
        return runEvalScript("addItem('" + escapedName +"', " +
                                     "'" + data.item_type + "')")
            .then(function(result){
                log.warn("get_items: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_items', function (data) {
        log.warn('Server called client route "get_items":', data);
        return runEvalScript("getItems("  + data.comps + "," +
                                            data.folders + "," +
                                            data.footages + ")")
            .then(function(result){
                log.warn("get_items: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.select_items', function (data) {
        log.warn('Server called client route "select_items":', data);
        return runEvalScript("selectItems("  + JSON.stringify(data.items) + ")")
            .then(function(result){
                log.warn("select_items: " + result);
                return result;
            });
    });


    RPC.addRoute('AfterEffects.get_selected_items', function (data) {
        log.warn('Server called client route "get_selected_items":', data);
        return runEvalScript("getSelectedItems(" + data.comps + "," +
                                                   data.folders + "," +
                                                   data.footages  + ")")
            .then(function(result){
                log.warn("get_items: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.import_file', function (data) {
        log.warn('Server called client route "import_file":', data);
        var escapedPath = EscapeStringForJSX(data.path);
        var escapedName = EscapeStringForJSX(data.item_name);
        var escapedOptions = EscapeStringForJSX(
            JSON.stringify(data.import_options));
        return runEvalScript("importFile('" + escapedPath +"', " +
                                         "'" + escapedName + "'," +
                                         "'" + escapedOptions + "')")
            .then(function(result){
                log.warn("importFile: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.replace_item', function (data) {
        log.warn('Server called client route "replace_item":', data);
        var escapedPath = EscapeStringForJSX(data.path);
        var escapedName = EscapeStringForJSX(data.item_name);
        return runEvalScript("replaceItem(" + data.item_id + ", " +
                                     "'" + escapedPath + "', " +
                                     "'" + escapedName + "')")
            .then(function(result){
                log.warn("replaceItem: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.rename_item', function (data) {
        log.warn('Server called client route "rename_item":', data);
        var escapedName = EscapeStringForJSX(data.item_name);
        return runEvalScript("renameItem(" + data.item_id + ", " +
                                         "'" + escapedName + "')")
            .then(function(result){
                log.warn("renameItem: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.delete_item', function (data) {
        log.warn('Server called client route "delete_item":', data);
        return runEvalScript("deleteItem(" + data.item_id + ")")
            .then(function(result){
                log.warn("deleteItem: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.imprint', function (data) {
        log.warn('Server called client route "imprint":', data);
        var escaped = EscapeStringForJSX(data.payload)
            .replace(/\n/g, "\\n");
        return runEvalScript("imprint('" + escaped +"')")
            .then(function(result){
                log.warn("imprint: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.set_label_color', function (data) {
        log.warn('Server called client route "set_label_color":', data);
        return runEvalScript("setLabelColor(" + data.item_id + "," +
                                                data.color_idx + ")")
            .then(function(result){
                log.warn("imprint: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_comp_properties', function (data) {
        log.warn('Server called client route "get_comp_properties":', data);
        return runEvalScript("getCompProperties(" + data.item_id + ")")
            .then(function(result){
                log.warn("get_comp_properties: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.set_comp_properties', function (data) {
        log.warn('Server called client route "set_work_area":', data);
        return runEvalScript("setCompProperties(" + data.item_id + ',' +
                                              data.start + ',' +
                                              data.duration + ',' +
                                              data.frame_rate + ',' +
                                              data.width + ',' +
                                              data.height + ")")
            .then(function(result){
                log.warn("set_comp_properties: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.saveAs', function (data) {
        log.warn('Server called client route "saveAs":', data);
        var escapedPath = EscapeStringForJSX(data.image_path);
        return runEvalScript("saveAs('" + escapedPath + "', " +
                                     data.as_copy + ")")
            .then(function(result){
                log.warn("saveAs: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.save', function (data) {
        log.warn('Server called client route "save":', data);
        return runEvalScript("save()")
            .then(function(result){
                log.warn("save: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_render_info', function (data) {
        log.warn('Server called client route "get_render_info":', data);
        return runEvalScript("getRenderInfo(" + data.comp_id +")")
            .then(function(result){
                log.warn("get_render_info: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_output_module_info', function (data) {
        log.warn('Server called client route "get_output_module_info":', data);
        return runEvalScript("getOutputModuleInfo(" + data.comp_id +")")
            .then(function(result){
                log.warn("get_output_module_info: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.apply_output_module', function (data) {
        log.warn('Server called client route "apply_output_module":', data);
        var escapedExtension = EscapeStringForJSX(data.extension || "");
        var escapedCodec = EscapeStringForJSX(data.codec || "");
        return runEvalScript("applyOutputModule(" + data.comp_id + "," +
                             data.index + ",'" + escapedExtension + "','" +
                             escapedCodec + "')")
            .then(function(result){
                log.warn("apply_output_module: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.fix_output_module', function (data) {
        log.warn('Server called client route "fix_output_module":', data);
        var escapedName = EscapeStringForJSX(data.file_name || "");
        var escapedTemplate = EscapeStringForJSX(data.template || "");
        var escapedExtension = EscapeStringForJSX(data.extension || "");
        var escapedCodec = EscapeStringForJSX(data.codec || "");
        return runEvalScript("fixOutputModule(" + data.comp_id + "," +
                             data.index + ",'" + escapedName + "','" +
                             escapedTemplate + "','" + escapedExtension +
                             "','" + escapedCodec + "')")
            .then(function(result){
                log.warn("fix_output_module: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_missing_layer_sources', function (data) {
        log.warn('Server called client route ' +
                 '"get_missing_layer_sources":', data);
        return runEvalScript("getMissingLayerSources(" + data.comp_id + ")")
            .then(function(result){
                log.warn("get_missing_layer_sources: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.get_audio_url', function (data) {
        log.warn('Server called client route "get_audio_url":', data);
        return runEvalScript("getAudioUrlForComp(" + data.item_id + ")")
            .then(function(result){
                log.warn("getAudioUrlForComp: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.import_background', function (data) {
        log.warn('Server called client route "import_background":', data);
        var escapedName = EscapeStringForJSX(data.comp_name);
        return runEvalScript("importBackground(" + data.comp_id + ", " +
                                               "'" + escapedName + "', " +
                                               JSON.stringify(data.files) + ")")
            .then(function(result){
                log.warn("importBackground: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.reload_background', function (data) {
        log.warn('Server called client route "reload_background":', data);
        var escapedName = EscapeStringForJSX(data.comp_name);
        return runEvalScript("reloadBackground(" + data.comp_id + ", " +
                                               "'" + escapedName + "', " +
                                               JSON.stringify(data.files) + ")")
            .then(function(result){
                log.warn("reloadBackground: " + result);
                return result;
            });
    });

   RPC.addRoute('AfterEffects.add_item_as_layer', function (data) {
       log.warn('Server called client route "add_item_as_layer":', data);
       return runEvalScript("addItemAsLayerToComp(" + data.comp_id + ", " +
                                                      data.item_id + "," +
                                                  " null )")
           .then(function(result){
               log.warn("addItemAsLayerToComp: " + result);
               return result;
           });
   });

   RPC.addRoute('AfterEffects.add_item_instead_placeholder', function (data) {
    log.warn('Server called client route "add_item_instead_placeholder":', data);
    return runEvalScript("addItemInstead(" + data.placeholder_item_id + ", " +
                                             data.item_id + ")")
        .then(function(result){
            log.warn("add_item_instead_placeholder: " + result);
            return result;
        });
   });
  
   RPC.addRoute('AfterEffects.add_comp_to_render_queue', function (data) {
       log.warn('Server called client route "add_comp_to_render_queue":', data);
       var outputPath = "undefined";
       if (data.output_path) {
           outputPath = "'" + EscapeStringForJSX(data.output_path) + "'";
       }
       return runEvalScript("addCompToRenderQueue(" + data.comp_id + ", " +
           outputPath + ")")
           .then(function (result) {
               log.warn("add_comp_to_render_queue: " + result);
               return result;
           });
   });

   RPC.addRoute('AfterEffects.remove_comp_from_render_queue', function (data) {
       log.warn('Server called client route "remove_comp_from_render_queue":', data);
       return runEvalScript("removeCompFromRenderQueue(" + data.comp_id + ")")
           .then(function (result) {
               log.warn("remove_comp_from_render_queue: " + result);
               return result;
           });
   });

   RPC.addRoute('AfterEffects.remove_duplicate_render_queue_items', function (data) {
       log.warn('Server called client route "remove_duplicate_render_queue_items":', data);
       return runEvalScript("removeDuplicateRenderQueueItems(" + data.comp_id + ")")
           .then(function (result) {
               log.warn("remove_duplicate_render_queue_items: " + result);
               return result;
           });
   });

   RPC.addRoute('AfterEffects.get_render_queue_comps', function (data) {
       log.warn('Server called client route "get_render_queue_comps":', data);
       return runEvalScript("getRenderQueueComps()")
           .then(function (result) {
               log.warn("get_render_queue_comps: " + result);
               return result;
           });
   });

   RPC.addRoute('AfterEffects.render', function (data) {
    log.warn('Server called client route "render":', data);
    var escapedPath = EscapeStringForJSX(data.folder_url);
    return runEvalScript("render('" + escapedPath +"', " + data.comp_id + ")")
        .then(function(result){
            log.warn("render: " + result);
            return result;
        });
    });

    RPC.addRoute('AfterEffects.get_extension_version', function (data) {
      log.warn('Server called client route "get_extension_version":', data);
      return get_extension_version();
    });

    RPC.addRoute('AfterEffects.get_app_version', function (data) {
        log.warn('Server called client route "get_app_version":', data);
        return runEvalScript("getAppVersion()")
            .then(function(result){
                log.warn("get_app_version: " + result);
                return result;
            });
    });

    RPC.addRoute('AfterEffects.add_placeholder', function (data) {
        log.warn('Server called client route "add_placeholder":', data);
        var escapedName = EscapeStringForJSX(data.name);
        return runEvalScript("addPlaceholder('" + escapedName +"',"+
                                              data.width + ',' +
                                              data.height + ',' +
                                              data.fps + ',' +
                                              data.duration + ")")
            .then(function(result){
                log.warn("add_placeholder: " + result);
                return result;
            });
    });

     RPC.addRoute('AfterEffects.close', function (data) {
        log.warn('Server called client route "close":', data);
        return runEvalScript("close()");
    });

    RPC.addRoute('AfterEffects.print_msg', function (data) {
        log.warn('Server called client route "print_msg":', data);
        var escaped_msg = EscapeStringForJSX(data.msg);
        return runEvalScript("printMsg('" + escaped_msg +"')")
            .then(function(result){
                log.warn("print_msg: " + result);
                return result;
            });
    });
}

/** main entry point **/
startUp("WEBSOCKET_URL");

(function () {
    'use strict';

    var csInterface = new CSInterface();


    function init() {

        themeManager.init();

        $("#btn_test").click(function () {
            csInterface.evalScript('sayHello()');
        });
    }

    init();

}());

function EscapeStringForJSX(str){
    // Replaces:
    //  \ with \\
    //  ' with \'
    //  " with \"
    // See: https://stackoverflow.com/a/3967927/5285364
    return str.replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/"/g,'\\"');
}

function runEvalScript(script) {
    // because of asynchronous nature of functions in jsx
    // this waits for response
    return new Promise(function(resolve, reject){
        csInterface.evalScript(script, resolve);
    });
}
