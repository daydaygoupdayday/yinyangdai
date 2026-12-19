//! Converts the raw array emitted by the in-game Python reader into the
//! `mumu-snapshot-v1` payload understood by `super::normalize_payload`.

use chrono::{DateTime, Utc};
use serde_json::{json, Map, Value};

use super::{ReadError, Task};

const ATTRS: [&str; 11] = [
    "hp_flat",
    "defense_flat",
    "attack_flat",
    "hp_rate",
    "defense_rate",
    "attack_rate",
    "speed",
    "crit_rate",
    "crit_damage",
    "effect_hit",
    "effect_resist",
];

pub(super) fn convert(raw: &Value, selections: &[String], task: &Task) -> Result<Value, ReadError> {
    let sections = raw
        .as_array()
        .filter(|sections| sections.len() >= 17)
        .ok_or_else(ReadError::invalid)?;
    task.check("parsing")?;
    let player = player(&sections[0])?;
    let captured_at = captured_at(&sections[15]);
    let mut scope = Map::new();
    for key in [
        "souls",
        "heroes",
        "items",
        "realmCards",
        "guild",
        "taskRecords",
    ] {
        // Guild support is confirmed by the last member of section 8. Keep it
        // false until that object is present so a missing guild is reported
        // as a partial snapshot instead of an invented empty guild.
        let enabled = key != "guild" && selections.iter().any(|group| group == key);
        scope.insert(key.into(), json!(enabled));
    }

    let mut payload = json!({
        "format": "mumu-snapshot-v1",
        "source": "mumu",
        "capturedAt": captured_at,
        "player": player,
        "scope": scope,
        "excludedCount": 0,
        "excludedHeroCount": 0,
        "heroesBagCount": 0,
        "heroesBagEntries": [],
    });

    if selected(selections, "guild") {
        if let Ok(value) = guild(&sections[8]) {
            payload["guild"] = value;
            payload["scope"]["guild"] = json!(true);
        }
    }
    if selected(selections, "souls") {
        payload["hero_equips"] = json!(souls(&sections[3], task)?);
        payload["equipPresets"] = sections[4].clone();
        payload["lineupPresets"] = sections[16]
            .get("lineupPresets")
            .cloned()
            .unwrap_or_else(|| json!({}));
    }
    if selected(selections, "heroes") {
        payload["heroes"] = json!(heroes(&sections[2], task)?);
        let bag = sections[9].as_array().ok_or_else(ReadError::invalid)?;
        payload["heroesBagCount"] = json!(bag
            .first()
            .and_then(Value::as_u64)
            .ok_or_else(ReadError::invalid)?);
        payload["heroesBagEntries"] = json!(&bag[1..]);
        payload["heroBookShards"] = sections[5].clone();
        payload["hunlings"] = sections[13]
            .get("hunlings")
            .cloned()
            .unwrap_or_else(|| json!([]));
    }
    if selected(selections, "items") {
        payload["currency"] = json!(currency(&sections[1])?);
        payload["collections"] = sections[14]
            .get("collections")
            .cloned()
            .unwrap_or_else(|| sections[14].clone());
    }
    if selected(selections, "realmCards") || selected(selections, "taskRecords") {
        // Preserve the original row shape; the engine reads realm card state
        // from taskRecords.realmCardStatus.
        payload["realmCards"] = sections[6].clone();
        payload["taskRecords"] = sections[12].clone();
    }

    Ok(payload)
}

fn selected(selections: &[String], group: &str) -> bool {
    selections.iter().any(|value| value == group)
}

fn player(section: &Value) -> Result<Value, ReadError> {
    let row = section.as_array().ok_or_else(ReadError::invalid)?;
    let short_id = row
        .first()
        .and_then(id_string)
        .ok_or_else(ReadError::invalid)?;
    let name = row
        .get(2)
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|name| !name.is_empty())
        .ok_or_else(ReadError::invalid)?;
    let server_name = row.get(4).and_then(Value::as_str).unwrap_or("");
    let meta = row
        .get(5)
        .filter(|value| value.is_object())
        .cloned()
        .unwrap_or_else(|| json!({}));
    Ok(json!({
        "shortId": short_id,
        "serverId": row.get(1).cloned().unwrap_or_else(|| json!(0)),
        "name": name,
        "level": row.get(3).cloned().unwrap_or_else(|| json!(0)),
        "serverName": server_name,
        "platform": "android",
        "playerMeta": meta,
    }))
}

fn captured_at(meta: &Value) -> String {
    let timestamp = meta.get("capturedAt").and_then(Value::as_f64).or_else(|| {
        meta.get("capturedAt")
            .and_then(Value::as_i64)
            .map(|v| v as f64)
    });
    let parsed = timestamp.and_then(|value| {
        if value > 1_000_000_000_000.0 {
            DateTime::from_timestamp_millis(value as i64)
        } else {
            DateTime::from_timestamp(value as i64, 0)
        }
    });
    parsed.unwrap_or_else(Utc::now).to_rfc3339()
}

fn souls(section: &Value, task: &Task) -> Result<Vec<Value>, ReadError> {
    let rows = section.as_array().ok_or_else(ReadError::invalid)?;
    let mut result = Vec::with_capacity(rows.len());
    for row in rows {
        task.check("parsing")?;
        result.push(soul(row)?);
    }
    Ok(result)
}

fn soul(row: &Value) -> Result<Value, ReadError> {
    let row = row.as_array().ok_or_else(ReadError::invalid)?;
    let slot = row
        .get(3)
        .and_then(Value::as_u64)
        .filter(|slot| *slot < 6)
        .ok_or_else(ReadError::invalid)?
        + 1;
    let quality = row
        .get(2)
        .and_then(Value::as_u64)
        .filter(|quality| (1..=6).contains(quality))
        .ok_or_else(ReadError::invalid)?;
    let level = row
        .get(5)
        .and_then(Value::as_u64)
        .filter(|level| *level <= 15)
        .ok_or_else(ReadError::invalid)?;
    let main = row
        .get(10)
        .and_then(Value::as_array)
        .filter(|main| main.len() >= 2)
        .ok_or_else(ReadError::invalid)?;
    let main_type = attr_name(main.first().ok_or_else(ReadError::invalid)?);
    let main_value = main
        .get(1)
        .filter(|value| value.is_number())
        .cloned()
        .ok_or_else(ReadError::invalid)?;

    let mut attributes = Vec::new();
    if let Some(substats) = row.get(9).and_then(Value::as_array) {
        for attr in substats.iter().take(5) {
            let attr = attr.as_array().ok_or_else(ReadError::invalid)?;
            let kind = attr_name(attr.first().ok_or_else(ReadError::invalid)?);
            let value = attr
                .get(1)
                .filter(|value| value.is_number())
                .cloned()
                .ok_or_else(ReadError::invalid)?;
            let count = attr
                .get(2)
                .and_then(Value::as_u64)
                .map(|count| json!(count))
                .unwrap_or(Value::Null);
            attributes.push(json!({
                "type": kind,
                "value": value,
                "enhancementCount": count,
                "fixedAttribute": false,
            }));
        }
    }

    let id = row
        .first()
        .and_then(id_string)
        .ok_or_else(ReadError::invalid)?;
    let set_id = row
        .get(1)
        .and_then(id_string)
        .ok_or_else(ReadError::invalid)?;
    let equipped = row.get(8).and_then(Value::as_bool).unwrap_or(false);
    Ok(json!({
        "id": id,
        "setId": set_id,
        "slot": slot,
        "quality": quality,
        "level": level,
        "mainAttrType": main_type,
        "mainAttrValue": main_value,
        "subAttributes": attributes,
        "equippedState": if equipped { json!("已装备") } else { Value::Null },
        "locked": row.get(7).and_then(Value::as_bool).unwrap_or(false),
        "garbage": false,
        "initialSubstatCount": Value::Null,
    }))
}

fn heroes(section: &Value, task: &Task) -> Result<Vec<Value>, ReadError> {
    let rows = section.as_array().ok_or_else(ReadError::invalid)?;
    let mut result = Vec::with_capacity(rows.len());
    for row in rows {
        task.check("parsing")?;
        result.push(hero(row)?);
    }
    Ok(result)
}

fn hero(row: &Value) -> Result<Value, ReadError> {
    let row = row.as_array().ok_or_else(ReadError::invalid)?;
    let instance = row
        .first()
        .and_then(id_string)
        .ok_or_else(ReadError::invalid)?;
    let kind = row
        .get(1)
        .and_then(id_string)
        .ok_or_else(ReadError::invalid)?;
    let level = row
        .get(3)
        .and_then(Value::as_u64)
        .ok_or_else(ReadError::invalid)?;
    let star = row
        .get(8)
        .and_then(Value::as_u64)
        .filter(|star| (1..=6).contains(star))
        .ok_or_else(ReadError::invalid)?;
    let skin = row.get(11).and_then(Value::as_u64).filter(|skin| *skin > 0);
    Ok(json!({
        "instanceId": instance,
        "shikigamiId": kind,
        "star": star,
        "level": level,
        "exp": row.get(4).cloned().unwrap_or_else(|| json!(0)),
        "skinId": skin.map_or(Value::Null, |skin| json!(skin)),
        "skills": row.get(9).cloned().unwrap_or_else(|| json!([])),
        "locked": row.get(7).and_then(Value::as_bool).unwrap_or(false),
        "awakened": row.get(10).and_then(Value::as_u64).unwrap_or(0) == 1,
        "selectedSkillIds": [],
    }))
}

fn guild(section: &Value) -> Result<Value, ReadError> {
    let row = section.as_array().ok_or_else(ReadError::invalid)?;
    let extra = row
        .get(13)
        .filter(|value| value.is_object())
        .cloned()
        .ok_or_else(ReadError::invalid)?;
    let name = extra
        .get("name")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|name| !name.is_empty())
        .ok_or_else(ReadError::invalid)?;
    Ok(json!({
        "id": row.first().and_then(id_string).unwrap_or_default(),
        "shortId": row.get(2).cloned().unwrap_or(Value::Null),
        "activeRank": rank(row.get(3)),
        "pvpRank": rank(row.get(4)),
        "activeMemberCount": row.get(5).cloned().unwrap_or(Value::Null),
        "funds": row.get(6).cloned().unwrap_or(Value::Null),
        "guildBadge": row.get(7).cloned().unwrap_or(Value::Null),
        "createTime": row.get(8).cloned().unwrap_or(Value::Null),
        "level": row.get(9).cloned().unwrap_or(Value::Null),
        "pvpScore": row.get(10).cloned().unwrap_or(Value::Null),
        "members": row.get(11).cloned().unwrap_or_else(|| json!([])),
        "creatorId": row.get(1).and_then(id_string).unwrap_or_default(),
        "serverId": row.get(12).cloned().unwrap_or(Value::Null),
        "extra": extra,
        // Keep the name for the normalizer even if the game object changes.
        "name": name,
    }))
}

fn currency(section: &Value) -> Result<Value, ReadError> {
    let values = section.as_array().ok_or_else(ReadError::invalid)?;
    let keys = [
        "coin",
        "jade",
        "action_point",
        "auto_point",
        "honor",
        "medal",
        "contrib",
        "totem_pass",
        "s_jade",
        "skin_token",
        "realm_raid_pass",
        "broken_amulet",
        "mystery_amulet",
        "ar_amulet",
        "ofuda",
        "gold_ofuda",
        "scale",
        "reverse_scale",
        "demon_soul",
        "foolery_pass",
        "sp_skin_token",
    ];
    let mut result = Map::new();
    for (index, key) in keys.iter().enumerate() {
        let value = values
            .get(index)
            .and_then(Value::as_u64)
            .ok_or_else(ReadError::invalid)?;
        result.insert((*key).into(), json!(value));
    }
    Ok(Value::Object(result))
}

fn attr_name(value: &Value) -> String {
    match value.as_u64() {
        Some(index) if (index as usize) < ATTRS.len() => ATTRS[index as usize].to_string(),
        Some(index) => format!("attr_{index}"),
        None => value
            .as_str()
            .map(str::to_owned)
            .unwrap_or_else(|| "attr_unknown".to_string()),
    }
}

fn rank(value: Option<&Value>) -> Value {
    match value {
        Some(value) if value.as_i64().is_some_and(|rank| rank < 0) => Value::Null,
        Some(value) => value.clone(),
        None => Value::Null,
    }
}

fn id_string(value: &Value) -> Option<String> {
    value
        .as_str()
        .map(str::to_owned)
        .or_else(|| value.as_i64().map(|value| value.to_string()))
        .or_else(|| value.as_u64().map(|value| value.to_string()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn maps_rate_attribute_enum_indices_in_game_order() {
        // Game raw enum: 4 = attack_rate? No: engine/game mapping has
        // 4 = defense_rate and 5 = attack_rate; the legacy reader swapped them.
        assert_eq!(attr_name(&json!(4)), "defense_rate");
        assert_eq!(attr_name(&json!(5)), "attack_rate");
        assert_eq!(attr_name(&json!(3)), "hp_rate");
        assert_eq!(attr_name(&json!(8)), "crit_damage");
    }

    #[test]
    fn currency_uses_all_21_source_positions() {
        let values = json!([
            100788329, 50959, 86076, 500, 22150, 53131, 18386, 369, 7, 3230, 8, 6502, 31, 8, 1126,
            70, 1713, 41708, 17510, 2751, 480
        ]);
        let parsed = currency(&values).unwrap();
        assert_eq!(parsed["auto_point"], 500);
        assert_eq!(parsed["honor"], 22150);
        assert_eq!(parsed["s_jade"], 7);
        assert_eq!(parsed["mystery_amulet"], 31);
        assert_eq!(parsed["contrib"], 18386);
        assert_eq!(parsed.as_object().unwrap().len(), 21);
        assert!(currency(&json!([1, 2, 3, 4, 5])).is_err());
    }
}
