//! The CAD4Ai panel in SolidCraft.
//!
//! The plugin computes nothing: it shows `<key>/state.json` of the granted folder and writes the person's requests
//! beside it. The other side is `viewer/cadtools/sc/serve.py` of CAD4Ai. `<key>` is in the design's metadata.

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

struct Plugin;

impl exports::craft::plugin::entry::Guest for Plugin {
    fn execute(entry: String, params: String) -> Result<String, PluginError> {
        let params: Value = serde_json::from_str(&params).map_err(|e| invalid("params", e))?;
        let Some(key) = key()? else {
            clear("Not a CAD4Ai model. In Claude: cad4ai sc show <model>.cad4ai")?;
            return if entry == "refresh" { Ok("{}".into()) } else { Err(PluginError::Unsupported("this design is not a CAD4Ai model".into())) };
        };
        match entry.as_str() {
            "refresh" => {
                let state = state(&key)?;
                show(&state)?;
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
                forms::open(if p["type"] == "bool" { "set-switch" } else { "set-parameter" }, &json!({"name": row, "value": on}).to_string())?;
                Ok("{}".into())
            }
            "message" => {
                forms::open("ask", &json!({"text": ""}).to_string())?;
                Ok("{}".into())
            }
            "set-parameter" | "set-switch" => request(&key, json!({"do": "set", "name": params["name"], "value": params["value"]})),
            "ask" => request(&key, json!({"do": "ask", "text": params["text"]})),
            "undo" => request(&key, json!({"do": "undo"})),
            "checks" => request(&key, json!({"do": "checks"})),
            "open-variant" => {
                let row = params["row"].as_str().ok_or_else(|| invalid("row", "select a variant first"))?;
                request(&key, json!({"do": "variant", "name": row}))
            }
            _ => Err(invalid("entry", format!("no entry `{entry}`"))),
        }
    }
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

fn show(state: &Value) -> Result<(), PluginError> {
    let status = plain(&state["status"]);
    let mut cells = vec![text("/status/text", if status.is_empty() { "ready" } else { &status })];
    let mut row = 0;
    let mut group = String::new();
    for p in state["params"].as_array().into_iter().flatten() {
        let name = plain(&p["name"]);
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
    for (i, line) in state["checks"].as_array().into_iter().flatten().enumerate() {
        cells.push(text(&format!("/checks/{i}/id"), &i.to_string()));
        cells.push(text(&format!("/checks/{i}/line"), &plain(line)));
    }
    ui::clear_data(PANEL)?;
    ui::set_data(PANEL, &cells)
}

impl exports::craft::plugin::ui_provider::Guest for Plugin {
    /// The same panel as `runtime.ui` in plugin.json; the host compares the two on every run.
    fn describe() -> Declarations {
        let button = |label: &str, entry: &str| ButtonSpec { label: label.into(), icon: None, entry: entry.into() };
        let table = |bind: &str, columns: &[(&str, &str)], select: SelectionMode, on_edit: Option<&str>| {
            Node {
                widget: Widget::Table(TableSpec {
                    bind: bind.into(),
                    row_id: "id".into(),
                    columns: columns.iter().map(|(k, l)| Column { key: (*k).into(), label: (*l).into(), unit: None }).collect(),
                    select,
                    on_select: None,
                    on_edit: on_edit.map(Into::into),
                }),
            }
        };
        let status = Field { key: "text".into(), label: "Status".into(), kind: FieldKind::Text, choices: vec![], on_change: None };
        let tab = |label: &str, child: u32| Tab { label: label.into(), child };
        let nodes = vec![
            Node { widget: Widget::Group(vec![1, 2, 3]) },
            Node { widget: Widget::Form(FormSpec { bind: "/status".into(), fields: vec![status] }) },
            Node {
                widget: Widget::Toolbar(vec![
                    button("Message", "message"),
                    button("Undo", "undo"),
                    button("Check", "checks"),
                    button("Refresh", "refresh"),
                ]),
            },
            Node { widget: Widget::Tabs(vec![tab("Parameters", 4), tab("Variants", 5), tab("Checks", 6)]) },
            table(
                "/params",
                &[("name", "Parameter"), ("value", "Value"), ("range", "Range"), ("comment", "Meaning")],
                SelectionMode::Single,
                Some("edit"),
            ),
            table("/variants", &[("name", "Variant"), ("shown", "Shown")], SelectionMode::Single, Some("open-variant")),
            table("/checks", &[("line", "Result")], SelectionMode::None, None),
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
