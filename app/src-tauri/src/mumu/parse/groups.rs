use serde_json::{json, Map, Value};

use super::{identifier, integer, normalize_souls, ReadError, Task};

pub(super) fn project(
    group: &str,
    payload: &Value,
    source: &mut Value,
    normalized: &mut Map<String, Value>,
    task: &Task,
) -> Result<(), ReadError> {
    match group {
        "souls" => {
            normalized.insert(
                "normalizedSouls".into(),
                json!(normalize_souls(payload, task)?),
            );
            copy_fields(
                payload,
                source,
                &[
                    "hero_equips",
                    "equipPresets",
                    "lineupPresets",
                    "excludedCount",
                ],
            );
        }
        "heroes" => {
            normalized.insert("normalizedShikigami".into(), json!(heroes(payload, task)?));
            copy_fields(
                payload,
                source,
                &[
                    "heroes",
                    "heroBookShards",
                    "heroesBagCount",
                    "heroesBagEntries",
                    "hunlings",
                ],
            );
        }
        "items" => {
            let currency = payload["currency"].as_object();
            if let Some(currency) = currency {
                if currency.values().any(|value| value.as_u64().is_none()) {
                    return Err(ReadError::invalid());
                }
            }
            let kinds = payload["collections"]["kinds"].as_object();
            if currency.is_none_or(Map::is_empty) && kinds.is_none_or(Map::is_empty) {
                return Err(ReadError::invalid());
            }
            normalized.insert(
                "normalizedItems".into(),
                currency.map_or_else(|| json!({}), |items| json!(items)),
            );
            if currency.is_some() {
                source["currency"] = payload["currency"].clone();
            }
            if kinds.is_some() {
                source["collections"] = payload["collections"].clone();
            }
        }
        "realmCards" => {
            let cards = payload["realmCards"].as_array();
            let status = payload["taskRecords"]
                .get("realmCardStatus")
                .or_else(|| payload.get("realmCardStatus"))
                .filter(|value| value.is_object());
            if cards.is_none() && status.is_none() {
                return Err(ReadError::invalid());
            }
            if let Some(cards) = cards {
                let mut rows = Vec::with_capacity(cards.len());
                for row in cards {
                    task.check("parsing")?;
                    rows.push(realm_card(row)?);
                }
                normalized.insert("normalizedRealmCards".into(), json!(rows));
                source["realmCards"] = json!(cards);
            }
            if let Some(status) = status {
                source["taskRecords"]["realmCardStatus"] = status.clone();
            }
        }
        "guild" => {
            let guild = &payload["guild"];
            if !guild["extra"]["name"]
                .as_str()
                .is_some_and(|name| !name.trim().is_empty())
            {
                return Err(ReadError::invalid());
            }
            source["guild"] = guild.clone();
        }
        "taskRecords" => {
            let tasks = &payload["taskRecords"];
            if !(tasks["daily"].is_object() || tasks["weekly"].is_object()) {
                return Err(ReadError::invalid());
            }
            copy_fields(
                tasks,
                &mut source["taskRecords"],
                &[
                    "schemaVersion",
                    "daily",
                    "weekly",
                    "fragmentGiftCooldown",
                    "pvpProfile",
                ],
            );
        }
        _ => return Err(ReadError::invalid()),
    }
    Ok(())
}

fn copy_fields(input: &Value, output: &mut Value, keys: &[&str]) {
    for key in keys {
        if let Some(value) = input.get(key) {
            output[*key] = value.clone();
        }
    }
}

fn heroes(payload: &Value, task: &Task) -> Result<Vec<Value>, ReadError> {
    if payload
        .get("excludedHeroCount")
        .is_some_and(|value| value.as_u64() != Some(0))
    {
        return Err(ReadError::invalid());
    }
    let mut rows = Vec::new();
    match &payload["heroes"] {
        Value::Object(entries) => {
            for (id, row) in entries {
                task.check("parsing")?;
                rows.push(hero(row, &json!(id))?);
            }
        }
        Value::Array(entries) => {
            for row in entries {
                task.check("parsing")?;
                rows.push(hero(row, &row["instanceId"])?);
            }
        }
        _ => return Err(ReadError::invalid()),
    }
    rows.sort_unstable_by(|a, b| a["instanceId"].as_str().cmp(&b["instanceId"].as_str()));
    if rows
        .windows(2)
        .any(|pair| pair[0]["instanceId"] == pair[1]["instanceId"])
    {
        return Err(ReadError::invalid());
    }
    Ok(rows)
}

fn hero(row: &Value, id: &Value) -> Result<Value, ReadError> {
    let instance = identifier(id, 200)?;
    let kind = identifier(row.get("shikigamiId").unwrap_or(&row["heroId"]), 200)?;
    integer(&row["star"], 1..=6)?;
    integer(&row["level"], 0..=i64::MAX as u64)?;
    let mut skills = Vec::new();
    if let Some(entries) = row
        .get("skills")
        .or_else(|| row.get("skinfo"))
        .and_then(Value::as_array)
    {
        for skill in entries {
            let (id, level) = if skill.is_array() {
                (&skill[0], &skill[1])
            } else {
                (&skill["skillId"], &skill["level"])
            };
            integer(id, 0..=i64::MAX as u64)?;
            integer(level, 0..=i64::MAX as u64)?;
            skills.push(json!({"skillId": id, "level": level}));
        }
    }
    Ok(json!({
        "instanceId": instance, "shikigamiId": kind, "star": row["star"], "level": row["level"],
        "exp": row["exp"], "skinId": row["skinId"], "skills": skills,
        "locked": row.get("locked").unwrap_or(&row["lock"]).as_bool().unwrap_or(false),
        "awakened": row["awakened"].as_bool().unwrap_or(row["awake"] == 1),
        "selectedSkillIds": row["selectedSkillIds"].as_array().cloned().unwrap_or_default(),
    }))
}

fn realm_card(row: &Value) -> Result<Value, ReadError> {
    let (id, item, star, count) = match row.as_array().map(Vec::as_slice) {
        // The legacy column after item ID can exceed six. Preserve it in `raw`.
        Some([id, item, _, _]) => (identifier(id, 200)?, item.clone(), Value::Null, json!(1)),
        Some([item, star, _]) => (String::new(), item.clone(), star.clone(), json!(1)),
        None if row.is_object() => (
            identifier(&row["id"], 200)?,
            row["itemId"].clone(),
            row["star"].clone(),
            row.get("count").cloned().unwrap_or(json!(1)),
        ),
        _ => return Err(ReadError::invalid()),
    };
    integer(&item, 1..=i64::MAX as u64)?;
    if !star.is_null() {
        integer(&star, 1..=6)?;
    }
    integer(&count, 1..=i64::MAX as u64)?;
    Ok(
        json!({"id": if id.is_empty() { Value::Null } else { json!(id) },
        "itemId": item, "star": star, "count": count, "raw": row}),
    )
}
