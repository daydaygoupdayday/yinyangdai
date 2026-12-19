use std::collections::HashSet;
use std::fs::{self, File, OpenOptions};
use std::io::{self, BufWriter, Read, Write};
use std::path::{Path, PathBuf};

use chrono::{DateTime, Utc};
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use uuid::Uuid;

use super::{ReadError, Task, GROUPS, MAX_BYTES, OUTPUT_PREFIX};

mod groups;
mod raw;

pub(super) fn normalize(path: &Path, groups: &[String], task: &Task) -> Result<Value, ReadError> {
    let metadata = fs::symlink_metadata(path).map_err(|_| ReadError::invalid())?;
    if !metadata.is_file() || metadata.len() == 0 || metadata.len() > MAX_BYTES {
        return Err(ReadError::invalid());
    }
    let mut input = File::open(path)
        .map_err(|_| ReadError::invalid())?
        .take(MAX_BYTES + 1);
    let mut bytes = Vec::new();
    let mut buffer = [0u8; 64 * 1024];
    loop {
        task.check("parsing")?;
        let count = input.read(&mut buffer).map_err(|_| ReadError::invalid())?;
        if count == 0 {
            break;
        }
        bytes.extend_from_slice(&buffer[..count]);
    }
    let after = input
        .get_ref()
        .metadata()
        .map_err(|_| ReadError::invalid())?;
    if bytes.len() as u64 != metadata.len()
        || after.len() != metadata.len()
        || after.modified().ok() != metadata.modified().ok()
    {
        return Err(ReadError::invalid());
    }
    let bytes = bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(&bytes);
    let document: Value = serde_json::from_slice(bytes).map_err(|_| ReadError::invalid())?;
    let payload = document.get("sourcePayload").unwrap_or(&document);
    normalize_payload(payload, groups, task)
}

/// Converts the raw array produced by the in-game reader straight into the
/// normalized document shape used by the rest of the import pipeline.
pub(super) fn from_raw(raw: &Value, groups: &[String], task: &Task) -> Result<Value, ReadError> {
    let payload = raw::convert(raw, groups, task)?;
    normalize_payload(&payload, groups, task)
}

fn normalize_payload(
    payload: &Value,
    selections: &[String],
    task: &Task,
) -> Result<Value, ReadError> {
    if payload["format"] != "mumu-snapshot-v1" {
        return Err(ReadError::invalid());
    }
    let player = &payload["player"];
    identifier(&player["shortId"], 128)?;
    name(&player["name"])?;
    let captured_at = payload["capturedAt"]
        .as_str()
        .and_then(|time| DateTime::parse_from_rfc3339(time).ok())
        .ok_or_else(ReadError::invalid)?
        .to_utc()
        .to_rfc3339();
    let mut source = json!({"format": "mumu-snapshot-v1", "source": "mumu",
        "capturedAt": captured_at, "player": player});
    let mut normalized = Map::new();
    let mut scope: Map<String, Value> = GROUPS
        .into_iter()
        .map(|key| (key.into(), json!(false)))
        .collect();
    let mut warnings = Vec::new();
    for group in selections {
        task.check("parsing")?;
        let result = if payload["scope"][group] == true {
            groups::project(group, payload, &mut source, &mut normalized, task)
        } else {
            Err(ReadError::invalid())
        };
        match result {
            Ok(()) => {
                scope.insert(group.clone(), json!(true));
            }
            Err(error) if error.code == "RESULT_INVALID" => {
                warnings.push(format!("{group}: 数据缺失或无效"))
            }
            Err(error) => return Err(error),
        }
    }
    if warnings.len() == selections.len() {
        if selections == ["souls"] {
            return Err(ReadError::invalid());
        }
        return Err(ReadError::new(
            "RESULT_INVALID",
            "parsing",
            "这个快照缺少所选数据组",
        ));
    }
    let completeness = if warnings.is_empty() {
        "complete"
    } else {
        "partial"
    };
    source["completeness"] = json!(completeness);
    source["scope"] = Value::Object(scope);
    source["warnings"] = json!(warnings);
    let mut hash_writer = DigestWriter::new(io::sink(), task, "parsing");
    serde_json::to_writer(&mut hash_writer, &source)
        .map_err(|_| serialization_error(task, "parsing"))?;
    let raw_sha256 = format!("{:x}", hash_writer.hash.finalize());
    let id = Uuid::new_v4();
    let mut document = json!({
        "version": 2, "snapshotId": id.to_string(), "fileName": format!("{OUTPUT_PREFIX}{id}.json"),
        "sourceKind": "mumu", "completeness": completeness, "capturedAt": captured_at,
        "importedAt": Utc::now().to_rfc3339(), "rawSha256": raw_sha256, "integrityMac": "",
        "soulCount": normalized.get("normalizedSouls").and_then(Value::as_array).map_or(0, Vec::len),
        "sourcePayload": source,
    });
    document
        .as_object_mut()
        .expect("normalized document is an object")
        .extend(normalized);
    Ok(document)
}

fn normalize_souls(payload: &Value, task: &Task) -> Result<Vec<Value>, ReadError> {
    if payload
        .get("excludedCount")
        .is_some_and(|value| value.as_u64() != Some(0))
    {
        return Err(ReadError::invalid());
    }
    let rows = payload["hero_equips"]
        .as_array()
        .filter(|rows| !rows.is_empty())
        .ok_or_else(ReadError::invalid)?;
    let mut normalized = Vec::with_capacity(rows.len());
    let mut ids = HashSet::new();
    for row in rows {
        task.check("parsing")?;
        let normalized_row = normalize_soul(row)?;
        if !ids.insert(
            normalized_row["source_stable_id"]
                .as_str()
                .ok_or_else(ReadError::invalid)?
                .to_owned(),
        ) {
            return Err(ReadError::invalid());
        }
        normalized.push(normalized_row);
    }
    Ok(normalized)
}

fn normalize_soul(row: &Value) -> Result<Value, ReadError> {
    let set = identifier(&row["setId"], 200)?;
    name(&row["mainAttrType"])?;
    number(&row["mainAttrValue"])?;
    integer(&row["slot"], 1..=6)?;
    integer(&row["quality"], 1..=6)?;
    integer(&row["level"], 0..=15)?;
    if !row["initialSubstatCount"].is_null() {
        integer(&row["initialSubstatCount"], 0..=5)?;
    }
    if !row["equippedState"].is_null() {
        identifier(&row["equippedState"], 200)?;
    }
    let substats = row["subAttributes"]
        .as_array()
        .filter(|values| values.len() <= 5)
        .ok_or_else(ReadError::invalid)?;
    let mut attributes = Vec::with_capacity(substats.len());
    for (index, attr) in substats.iter().enumerate() {
        name(&attr["type"])?;
        number(&attr["value"])?;
        let count = attr
            .get("enhancementCount")
            .filter(|value| !value.is_null());
        if let Some(count) = count {
            integer(count, 0..=i64::MAX as u64)?;
        }
        attributes.push(json!({
            "attribute_index": index, "attribute_type": attr["type"], "value": attr["value"],
            "enhancement_count": count, "enhancement_count_provenance": count.map(|_| "source"),
            "fixed_attribute": attr.get("fixedAttribute").and_then(Value::as_bool)
                .unwrap_or_else(|| attr.get("enhancementCount").is_some_and(Value::is_null)),
        }));
    }
    let source_json = serde_json::to_string(row).map_err(|_| ReadError::invalid())?;
    let (id, identity) = if row["id"].is_null() || row["id"] == 0 || row["id"] == "0" {
        (
            format!("composite-{:x}", Sha256::digest(source_json.as_bytes())),
            "composite",
        )
    } else {
        (identifier(&row["id"], 200)?, "stable")
    };
    Ok(json!({
        "source_stable_id": id, "set_id": set, "slot": row["slot"],
        "quality": row["quality"], "level": row["level"], "main_attr_type": row["mainAttrType"],
        "main_attr_value": row["mainAttrValue"], "initial_substat_count": row["initialSubstatCount"],
        "identity_quality": identity, "locked_in_source": row["locked"].as_bool(),
        "equipped_state": row["equippedState"], "discarded_in_source": row["garbage"].as_bool(),
        "source_json": source_json, "attributes": attributes,
    }))
}

fn identifier(value: &Value, max: usize) -> Result<String, ReadError> {
    if value.is_i64() || value.is_u64() {
        return Ok(value.to_string());
    }
    value
        .as_str()
        .map(str::trim)
        .filter(|value| (1..=max).contains(&value.chars().count()))
        .map(str::to_owned)
        .ok_or_else(ReadError::invalid)
}

fn name(value: &Value) -> Result<(), ReadError> {
    value
        .as_str()
        .filter(|name| (1..=200).contains(&name.trim().chars().count()))
        .map(|_| ())
        .ok_or_else(ReadError::invalid)
}

fn number(value: &Value) -> Result<(), ReadError> {
    value
        .as_f64()
        .filter(|value| value.is_finite() && *value >= 0.0)
        .map(|_| ())
        .ok_or_else(ReadError::invalid)
}

fn integer(value: &Value, range: std::ops::RangeInclusive<u64>) -> Result<(), ReadError> {
    value
        .as_u64()
        .filter(|value| range.contains(value))
        .map(|_| ())
        .ok_or_else(ReadError::invalid)
}

pub(super) struct Staged {
    pub(super) id: Uuid,
    pub(super) sha256: String,
    path: PathBuf,
}

impl Drop for Staged {
    fn drop(&mut self) {
        if let Err(error) = fs::remove_file(&self.path) {
            if error.kind() != io::ErrorKind::NotFound {
                log::warn!(
                    "stage=cleaning code=TEMP_REMOVE_FAILED error_kind={:?}",
                    error.kind()
                );
            }
        }
    }
}

pub(super) fn stage(directory: &Path, document: &Value, task: &Task) -> Result<Staged, ReadError> {
    let id = document["snapshotId"]
        .as_str()
        .and_then(|id| Uuid::parse_str(id).ok())
        .ok_or_else(ReadError::invalid)?;
    let path = directory.join(format!("{OUTPUT_PREFIX}{id}.json.tmp"));
    let file = OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&path)
        .map_err(|_| serialization_error(task, "writing"))?;
    let mut staged = Staged {
        id,
        path,
        sha256: String::new(),
    };
    let mut writer = BufWriter::new(DigestWriter::new(file, task, "writing"));
    serde_json::to_writer(&mut writer, document)
        .map_err(|_| serialization_error(task, "writing"))?;
    writer
        .flush()
        .map_err(|_| serialization_error(task, "writing"))?;
    writer
        .get_ref()
        .output
        .sync_all()
        .map_err(|_| serialization_error(task, "writing"))?;
    staged.sha256 = format!("{:x}", writer.get_ref().hash.clone().finalize());
    Ok(staged)
}

struct DigestWriter<'a, W> {
    output: W,
    hash: Sha256,
    length: u64,
    task: &'a Task,
    stage: &'static str,
}

impl<'a, W> DigestWriter<'a, W> {
    fn new(output: W, task: &'a Task, stage: &'static str) -> Self {
        Self {
            output,
            hash: Sha256::new(),
            length: 0,
            task,
            stage,
        }
    }
}

impl<W: Write> Write for DigestWriter<'_, W> {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        self.task
            .check(self.stage)
            .map_err(|_| io::Error::other("snapshot task stopped"))?;
        if self.length + bytes.len() as u64 > MAX_BYTES {
            return Err(io::Error::other("snapshot exceeds size limit"));
        }
        self.output.write_all(bytes)?;
        self.hash.update(bytes);
        self.length += bytes.len() as u64;
        Ok(bytes.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        self.output.flush()
    }
}

fn serialization_error(task: &Task, stage: &'static str) -> ReadError {
    task.check(stage)
        .err()
        .unwrap_or_else(|| ReadError::new("RESULT_INVALID", stage, "快照超出大小限制或无法保存"))
}

#[cfg(test)]
mod tests {
    use super::super::{CANCELLED, PREPARING, TIMEOUT};
    use super::*;
    use std::sync::atomic::AtomicU8;
    use std::time::Instant;

    fn fixture() -> Value {
        serde_json::from_str(include_str!(
            "../../../../re/fixtures/mumu-result-minimal.json"
        ))
        .unwrap()
    }

    fn task(phase: u8) -> Task {
        let started = Instant::now();
        Task {
            id: "test".into(),
            started,
            deadline: started + TIMEOUT,
            phase: AtomicU8::new(phase),
        }
    }

    #[test]
    fn preserves_stable_ids_value_units_and_unknown_enhancement_count() {
        let parsed = normalize_payload(&fixture(), &["souls".into()], &task(PREPARING)).unwrap();
        let soul = &parsed["normalizedSouls"][0];
        assert_eq!(soul["source_stable_id"], "00001");
        assert_eq!(soul["attributes"][0]["value"], json!(0.01707929735657777));
        assert_eq!(soul["attributes"][1]["value"], 10);
        assert!(soul["attributes"][1]["enhancement_count"].is_null());
        assert_eq!(soul["attributes"][1]["fixed_attribute"], true);
        let serialized = serde_json::to_vec(&parsed["sourcePayload"]).unwrap();
        assert_eq!(
            parsed["rawSha256"],
            format!("{:x}", Sha256::digest(serialized))
        );
    }

    #[test]
    fn rejects_missing_scope_and_stops_cancelled_tasks() {
        let mut input = fixture();
        assert_eq!(
            normalize_payload(&input, &["souls".into()], &task(CANCELLED))
                .unwrap_err()
                .code,
            "CANCELLED"
        );
        input["scope"]["souls"] = json!(false);
        assert_eq!(
            normalize_payload(&input, &["souls".into()], &task(PREPARING))
                .unwrap_err()
                .code,
            "RESULT_INVALID"
        );
    }

    #[test]
    fn projects_legacy_groups_and_reports_missing_souls() {
        let payload = serde_json::from_str(include_str!(
            "../../../../re/fixtures/mumu-result-groups.json"
        ))
        .unwrap();
        let selections = GROUPS
            .iter()
            .map(|key| (*key).to_owned())
            .collect::<Vec<_>>();
        let parsed = normalize_payload(&payload, &selections, &task(PREPARING)).unwrap();
        assert_eq!(parsed["completeness"], "partial");
        assert_eq!(parsed["sourcePayload"]["scope"]["souls"], false);
        assert_eq!(parsed["normalizedShikigami"][0]["skills"][0]["level"], 2);
        assert_eq!(parsed["normalizedShikigami"][0]["awakened"], true);
        assert_eq!(parsed["normalizedItems"]["coin"], 1200);
        assert_eq!(parsed["normalizedRealmCards"][0]["itemId"], 200444);
        assert!(parsed["normalizedRealmCards"][0]["star"].is_null());
        assert_eq!(parsed["normalizedRealmCards"][0]["raw"][2], 20);
        assert_eq!(parsed["sourcePayload"]["guild"]["extra"]["name"], "测试寮");
        assert_eq!(
            parsed["sourcePayload"]["taskRecords"]["daily"]["bossRetreat"]["challengeCompleted"],
            true
        );

        let only_tasks =
            normalize_payload(&payload, &["taskRecords".into()], &task(PREPARING)).unwrap();
        assert_eq!(only_tasks["completeness"], "complete");
        assert!(only_tasks["sourcePayload"]["taskRecords"]
            .get("realmCardStatus")
            .is_none());
        assert!(only_tasks.get("normalizedRealmCards").is_none());
    }

    #[test]
    fn accepts_real_snapshot_when_fixture_is_provided() {
        let Ok(path) = std::env::var("YINYANGDAI_REAL_SNAPSHOT") else {
            return;
        };
        let selections = GROUPS
            .iter()
            .map(|key| (*key).to_owned())
            .collect::<Vec<_>>();
        let parsed = normalize(Path::new(&path), &selections, &task(PREPARING)).unwrap();
        assert_eq!(parsed["sourceKind"], "mumu");
        assert!(!parsed["normalizedSouls"].as_array().unwrap().is_empty());
    }

    #[test]
    fn converts_real_raw_snapshot_when_provided() {
        let Ok(path) = std::env::var("YINYANGDAI_RAW_SNAPSHOT") else {
            return;
        };
        let raw: Value = serde_json::from_slice(&fs::read(path).unwrap()).unwrap();
        let selections = [
            "souls",
            "heroes",
            "items",
            "realmCards",
            "guild",
            "taskRecords",
        ]
        .iter()
        .map(|key| (*key).to_owned())
        .collect::<Vec<_>>();
        let parsed = from_raw(&raw, &selections, &task(PREPARING)).unwrap();
        assert_eq!(
            parsed["sourcePayload"]["player"]["shortId"],
            raw[0][0].to_string().trim_matches('"')
        );
        assert_eq!(parsed["completeness"], "complete");
        assert!(!parsed["normalizedSouls"].as_array().unwrap().is_empty());
        assert!(!parsed["normalizedShikigami"].as_array().unwrap().is_empty());
        assert_eq!(parsed["sourcePayload"]["heroesBagCount"], raw[9][0]);
        assert_eq!(parsed["normalizedItems"]["s_jade"], raw[1][8]);
        assert_eq!(parsed["normalizedItems"]["mystery_amulet"], raw[1][12]);
        assert!(parsed["sourcePayload"]["guild"]["extra"]["name"]
            .as_str()
            .is_some_and(|name| !name.is_empty()));
    }

    #[test]
    fn imports_real_raw_snapshot_when_enabled() {
        let (Ok(raw_path), Ok(url), Ok(token)) = (
            std::env::var("YINYANGDAI_RAW_SNAPSHOT"),
            std::env::var("YINYANGDAI_ENGINE_URL"),
            std::env::var("YINYANGDAI_ENGINE_TOKEN"),
        ) else {
            return;
        };
        let raw: Value = serde_json::from_slice(&fs::read(raw_path).unwrap()).unwrap();
        let selections = [
            "souls",
            "heroes",
            "items",
            "realmCards",
            "guild",
            "taskRecords",
        ]
        .iter()
        .map(|key| (*key).to_owned())
        .collect::<Vec<_>>();
        let document = from_raw(&raw, &selections, &task(PREPARING)).unwrap();
        let staged = stage(
            &super::super::source_directory(),
            &document,
            &task(PREPARING),
        )
        .unwrap();
        let response = reqwest::blocking::Client::new()
            .post(format!("{url}/characters/local-captures/mumu/read"))
            .header("X-Engine-Token", token)
            .json(&json!({
                "snapshot_id": staged.id.to_string(),
                "file_sha256": staged.sha256,
                "budget_ms": 30_000,
                "task_id": Uuid::new_v4().to_string(),
                "groups": selections,
            }))
            .send()
            .unwrap();
        let status = response.status();
        let body: Value = response.json().unwrap();
        assert!(status.is_success(), "{status} {body}");
        assert_eq!(
            body["imported"][0]["id"],
            raw[0][0].to_string().trim_matches('"')
        );
    }
}
