//! The CAD4Ai panel in SolidCraft.
//!
//! The plugin computes nothing: it shows `<key>/state.json` of the granted folder and writes the person's requests
//! beside it. The other side is `viewer/cadtools/sc/serve.py` (and `panel.py`) of CAD4Ai. `<key>` is in the design's
//! metadata.

wit_bindgen::generate!({ path: "wit", world: "panel-plugin" });

use craft::plugin::types::{Datum, FieldFailure, PluginError, Value as Cell};
use craft::plugin::ui::{
    self, ButtonSpec, Column, Declarations, DockZone, Field, FieldKind, FormSpec, Layout, Node, PanelSpec, SelectionMode, Tab, TableSpec,
    UiEvent, Widget,
};
use craft::plugin::{clock, commands, files, forms};
use serde_json::{json, Value};

const PANEL: &str = "model";
const GRANT: &str = "bridge";
const META: &str = "io.github.cad4ai.bridge";
// the folder of requests from a design that is no CAD4Ai model
const ANY: &str = "any";

struct Plugin;

impl exports::craft::plugin::entry::Guest for Plugin {
    fn execute(entry: String, params: String) -> Result<String, PluginError> {
        let params: Value = serde_json::from_str(&params).map_err(|e| invalid("params", e))?;
        let Some(key) = key()? else {
            // any other design, an empty tab too: Open works there, nothing else does
            if entry == "open" || entry == "dashboard" {
                return request(ANY, json!({"do": entry}));
            }
            let last = state(ANY).ok().map(|s| plain(&s["status"])).filter(|s| !s.is_empty());
            clear(&last.unwrap_or_else(|| "Not a CAD4Ai model: press Open and pick a .cad4ai".into()))?;
            return if entry == "refresh" { Ok("{}".into()) } else { Err(PluginError::Unsupported("this design is not a CAD4Ai model".into())) };
        };
        let row = || params["row"].as_str().filter(|r| !r.is_empty()).ok_or_else(|| invalid("row", "select a line first"));
        match entry.as_str() {
            "refresh" => {
                let state = state(&key)?;
                show(&key, &state)?;
                Ok(json!({"model": state["model"], "params": state["params"].as_array().map_or(0, Vec::len)}).to_string())
            }
            // A double-click on a parameter: its value in SolidCraft's own form; Apply runs `set-parameter`.
            "edit" => {
                let row = params["row"].as_str().unwrap_or_default();
                let state = state(&key)?;
                let Some(p) = state["params"].as_array().into_iter().flatten().find(|p| p["name"] == row) else {
                    return Ok("{}".into()); // a heading
                };
                let on = if p["type"] == "bool" { json!(p["value"] == true || p["value"] == 1) } else { p["value"].clone() };
                // a switch is 1 or 0: one entry for every type (a plugin may have 32)
                let on = if on.is_boolean() { json!(i32::from(on == true)) } else { on };
                ask_for("set-parameter", json!({"name": row, "value": on}))
            }
            "set-parameter" => request(&key, json!({"do": "set", "name": params["name"], "value": params["value"]})),
            // The search of the parameter table. It is kept beside the state, so Refresh keeps it.
            "find" => ask_for("search", json!({"text": filter(&key)})),
            "search" => {
                let text = params["text"].as_str().unwrap_or_default().trim().to_string();
                files::write_file(GRANT, &format!("{key}/find.json"), json!({"text": text}).to_string().as_bytes())?;
                show(&key, &state(&key)?)?;
                Ok(json!({"find": text}).to_string())
            }
            "message" => ask_for("ask", json!({"text": ""})),
            "ask" => request(&key, json!({"do": "ask", "text": params["text"]})),
            "undo" => request(&key, json!({"do": "undo"})),
            // the viewer's panels in a window beside SolidCraft (`cadtools/sc/dash.py`)
            "dashboard" => request(&key, json!({"do": "dashboard"})),
            "open" => request(&key, json!({"do": "open"})),
            "save" => request(&key, json!({"do": "save"})),
            "pack" => request(&key, json!({"do": "pack"})),
            "export" => ask_for("export-as", json!({"format": "step", "quality": "normal"})),
            "export-as" => request(&key, json!({"do": "export", "format": params["format"], "quality": params["quality"]})),
            "open-variant" => request(&key, json!({"do": "variant", "name": row()?})),
            "version-row" => ask_for("version", json!({"id": row()?, "action": "open"})),
            "version" => request(&key, json!({"do": "version", "id": params["id"], "action": params["action"]})),
            "radial" => ask_for("radial-at", json!({"percent": 50})),
            "radial-at" => request(&key, json!({"do": "explode", "mode": "radial", "percent": params["percent"]})),
            "disassembly" => request(&key, json!({"do": "explode", "mode": "dis"})),
            "assembly" => request(&key, json!({"do": "explode", "mode": "asm"})),
            // the button, or a double-click on a step (one entry for both: a plugin may have 32)
            "step-next" if params["event"] == "edit" => request(&key, json!({"do": "explode", "mode": "step", "n": row()?})),
            "step-next" => request(&key, json!({"do": "explode", "mode": "next"})),
            "checks" => request(&key, json!({"do": "checks"})),
            "fem" => ask_for("run-fem", json!({"part": "", "fix": "zmin", "load": "zmax=0,0,-100", "material": "", "elements": 40000})),
            "run-fem" => request(&key, merged("compute", "fem", &params)),
            "dfm" => ask_for("run-dfm", json!({"part": "", "process": "print"})),
            "run-dfm" => request(&key, merged("compute", "dfm", &params)),
            "optimise" => ask_for("run-optimise", json!({"vary": "", "objective": "mass", "conditions": "", "budget": 20, "apply": false})),
            "run-optimise" => request(&key, merged("compute", "optimize", &params)),
            "compare" => request(&key, json!({"do": "compute", "tool": "variants"})),
            "log-row" => ask_for("log-entry", json!({"id": row()?, "action": "ask Claude to fix"})),
            "log-entry" => request(&key, json!({"do": "log", "id": params["id"], "action": params["action"]})),
            _ => Err(invalid("entry", format!("no entry `{entry}`"))),
        }
    }
}

/// A panel button's icon, by its name in SolidCraft's own set (a panel takes no other); plugin.json says the same.
fn icon(entry: &str) -> Option<&'static str> {
    Some(match entry {
        "dashboard" => "panel_dock_right",
        "open" => "open",
        "save" => "save",
        "pack" => "briefcase",
        "export" => "export",
        "message" => "send",
        "undo" => "undo",
        "find" => "zoom",
        "refresh" => "refresh",
        "radial" | "disassembly" => "explode",
        "assembly" => "component",
        "step-next" => "chevron_right",
        "checks" => "inspect",
        "fem" | "optimise" => "compute",
        "dfm" => "measure",
        "compare" => "compare",
        _ => return None,
    })
}

/// SolidCraft's own form for the parameters of `entry`, filled in with `values`; Apply runs it.
fn ask_for(entry: &str, values: Value) -> Result<String, PluginError> {
    forms::open(entry, &values.to_string())?;
    Ok("{}".into())
}

/// The form's values as a request.
fn merged(action: &str, tool: &str, params: &Value) -> Value {
    let mut body = params.as_object().cloned().unwrap_or_default();
    body.insert("do".into(), json!(action));
    body.insert("tool".into(), json!(tool));
    Value::Object(body)
}

/// The design's folder name in the exchange folder, when CAD4Ai made the design.
fn key() -> Result<Option<String>, PluginError> {
    // (`document.metadata` counts as an edit command, so a `read` entry may not call it.)
    let ask = r#"{"timeline": false, "bodies": false, "sketches": false, "joints": false}"#;
    let reply: Value = serde_json::from_str(&commands::run("document.inspect", ask)?).map_err(|e| invalid("metadata", e))?;
    let key = reply["metadata"][META]["key"].as_str().unwrap_or_default();
    let plain = (1..=64).contains(&key.len()) && key.bytes().all(|b| b.is_ascii_alphanumeric());
    Ok(plain.then(|| key.to_string()))
}

fn state(key: &str) -> Result<Value, PluginError> {
    let bytes = files::read_file(GRANT, &format!("{key}/state.json"))?;
    serde_json::from_slice(&bytes).map_err(|e| invalid("state.json", e))
}

fn filter(key: &str) -> String {
    let read = files::read_file(GRANT, &format!("{key}/find.json")).ok();
    let v: Value = read.and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
    v["text"].as_str().unwrap_or_default().to_string()
}

/// Leave a request for CAD4Ai; its answer comes back as a new state.
fn request(key: &str, body: Value) -> Result<String, PluginError> {
    files::write_file(GRANT, &format!("{key}/request-{}.json", clock::now()), body.to_string().as_bytes())?;
    ui::set_data(PANEL, &[text("/status/text", "sent to CAD4Ai ...")])?;
    Ok(json!({"sent": body}).to_string())
}

fn text(path: &str, value: &str) -> Datum {
    Datum { path: path.into(), value: Cell::Text(value.into()) }
}

fn clear(status: &str) -> Result<(), PluginError> {
    ui::clear_data(PANEL)?;
    ui::set_data(PANEL, &[text("/status/text", status)])
}

fn plain(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Null => String::new(),
        v => v.to_string(),
    }
}

/// The rows of one list of the state as the table `name`: `id` from the row's own key, or its number.
fn table(cells: &mut Vec<Datum>, state: &Value, name: &str, id: Option<&str>, columns: &[&str]) {
    for (i, r) in state[name].as_array().into_iter().flatten().enumerate() {
        let row = id.map_or_else(|| i.to_string(), |k| plain(&r[k]));
        cells.push(text(&format!("/{name}/{i}/id"), &row));
        for c in columns {
            cells.push(text(&format!("/{name}/{i}/{c}"), &plain(&r[*c])));
        }
    }
}

fn show(key: &str, state: &Value) -> Result<(), PluginError> {
    let find = filter(key).to_lowercase();
    let mut status = plain(&state["status"]);
    if status.is_empty() {
        status = "ready".into();
    }
    if !find.is_empty() {
        status = format!("{status} · parameters with \"{find}\" (Find, empty = all)");
    }
    let mut cells = vec![text("/status/text", &status)];
    let mut row = 0;
    let mut group = String::new();
    for p in state["params"].as_array().into_iter().flatten() {
        let name = plain(&p["name"]);
        if !find.is_empty() && !["name", "comment", "group"].iter().any(|k| plain(&p[*k]).to_lowercase().contains(&find)) {
            continue;
        }
        if p["group"].as_str().unwrap_or_default() != group {
            group = plain(&p["group"]);
            cells.push(text(&format!("/params/{row}/id"), &format!("# {group}")));
            cells.push(text(&format!("/params/{row}/name"), &group));
            row += 1;
        }
        let at = |k: &str| format!("/params/{row}/{k}");
        let value = if p["type"] == "bool" { if p["value"] == 1 || p["value"] == true { "on".into() } else { "off".into() } } else { plain(&p["value"]) };
        let unit = plain(&p["unit"]);
        cells.push(text(&at("id"), &name));
        cells.push(text(&at("name"), &name));
        cells.push(text(&at("value"), &if unit.is_empty() || unit == "-" { value } else { format!("{value} {unit}") }));
        cells.push(text(&at("range"), &plain(&p["range"])));
        cells.push(text(&at("comment"), &plain(&p["comment"])));
        if !group.is_empty() {
            cells.push(Datum { path: at("indent"), value: Cell::Integer(1) });
        }
        row += 1;
    }
    for (i, v) in state["variants"].as_array().into_iter().flatten().enumerate() {
        cells.push(text(&format!("/variants/{i}/id"), &plain(&v["name"])));
        cells.push(text(&format!("/variants/{i}/name"), &plain(&v["name"])));
        cells.push(text(&format!("/variants/{i}/shown"), if v["active"] == true { "this design" } else { "" }));
    }
    table(&mut cells, state, "versions", Some("id"), &["when", "label", "params"]);
    table(&mut cells, state, "steps", Some("n"), &["n", "text"]);
    table(&mut cells, state, "checks", None, &["line"]);
    table(&mut cells, state, "results", None, &["line"]);
    table(&mut cells, state, "log", Some("id"), &["sev", "times", "what", "proposal"]);
    ui::clear_data(PANEL)?;
    ui::set_data(PANEL, &cells)
}

impl exports::craft::plugin::ui_provider::Guest for Plugin {
    /// The same panel as `runtime.ui` in plugin.json; the host compares the two on every run.
    fn describe() -> Declarations {
        let group = |children: &[u32]| Node { widget: Widget::Group(children.to_vec()) };
        let bar = |buttons: &[(&str, &str)]| Node {
            widget: Widget::Toolbar(buttons.iter().map(|(l, e)| ButtonSpec { label: (*l).into(), icon: icon(e).map(Into::into), entry: (*e).into() }).collect()),
        };
        let table = |bind: &str, columns: &[(&str, &str)], on_edit: Option<&str>| Node {
            widget: Widget::Table(TableSpec {
                bind: bind.into(),
                row_id: "id".into(),
                columns: columns.iter().map(|(k, l)| Column { key: (*k).into(), label: (*l).into(), unit: None }).collect(),
                select: if on_edit.is_some() { SelectionMode::Single } else { SelectionMode::None },
                on_select: None,
                on_edit: on_edit.map(Into::into),
            }),
        };
        let status = Field { key: "text".into(), label: "Status".into(), kind: FieldKind::Text, choices: vec![], on_change: None };
        let tabs = [("Parameters", 5), ("Variants", 6), ("Versions", 7), ("Explode", 8), ("Checks", 11), ("Compute", 14), ("Log", 18)];
        let nodes = vec![
            group(&[1, 2, 3, 4]),
            Node { widget: Widget::Form(FormSpec { bind: "/status".into(), fields: vec![status] }) },
            bar(&[("Dashboard", "dashboard"), ("Open", "open"), ("Save", "save"), ("Pack and Go", "pack"), ("Export", "export")]),
            bar(&[("Message", "message"), ("Undo", "undo"), ("Find", "find"), ("Refresh", "refresh")]),
            Node { widget: Widget::Tabs(tabs.iter().map(|(l, c)| Tab { label: (*l).into(), child: *c }).collect()) },
            table("/params", &[("name", "Parameter"), ("value", "Value"), ("range", "Range"), ("comment", "Meaning")], Some("edit")),
            table("/variants", &[("name", "Variant"), ("shown", "Shown")], Some("open-variant")),
            table("/versions", &[("when", "Saved"), ("label", "Label"), ("params", "Changed")], Some("version-row")),
            group(&[9, 10]),
            bar(&[("Radial", "radial"), ("Disassembly", "disassembly"), ("Assembly", "assembly"), ("Next step", "step-next")]),
            table("/steps", &[("n", "Step"), ("text", "Parts")], Some("step-next")),
            group(&[12, 13]),
            bar(&[("Run checks", "checks")]),
            table("/checks", &[("line", "Result")], None),
            group(&[15, 16, 17]),
            bar(&[("FEM", "fem"), ("DFM", "dfm"), ("Optimise", "optimise")]),
            bar(&[("Compare variants", "compare")]),
            table("/results", &[("line", "Result")], None),
            table("/log", &[("sev", "Severity"), ("times", "Times"), ("what", "Problem"), ("proposal", "Proposal")], Some("log-row")),
        ];
        let panel = PanelSpec {
            id: PANEL.into(),
            title: "CAD4Ai".into(),
            zones: vec![DockZone::Right, DockZone::Left, DockZone::Bottom],
            layout: Layout { root: 0, nodes },
        };
        Declarations { ui_version: 1, panels: vec![panel], workspaces: vec![] }
    }

    fn on_event(_event: UiEvent) -> Result<(), PluginError> {
        Ok(())
    }

    fn on_enter(_workspace: String) -> Result<(), PluginError> {
        Ok(())
    }

    fn on_exit(_workspace: String) -> Result<(), PluginError> {
        Ok(())
    }
}

fn invalid(field: &str, reason: impl ToString) -> PluginError {
    PluginError::InvalidInput(FieldFailure { field: field.into(), reason: reason.to_string() })
}

export!(Plugin);
