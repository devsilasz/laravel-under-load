use laravel::http::StatusCode;
use laravel::{db, prelude::*};
use serde_json::{Value, json};
use std::collections::BTreeMap;
use tokio::sync::Semaphore;

static CPU_SLOTS: Semaphore = Semaphore::const_new(4);

#[derive(serde::Serialize, db::FromRow)]
struct Post {
    id: i64,
    title: String,
    body: String,
}

pub fn error(status: u16) -> Response {
    let (code, message) = match status {
        400 => ("bad_request", "Requisição inválida."),
        404 => ("not_found", "Recurso não encontrado."),
        405 => ("method_not_allowed", "Método não permitido."),
        413 => ("payload_too_large", "Corpo muito grande."),
        415 => ("unsupported_media_type", "Use application/json."),
        422 => ("validation_error", "Dados inválidos."),
        _ => ("internal_error", "Erro interno."),
    };
    (
        StatusCode::from_u16(status).unwrap_or(StatusCode::INTERNAL_SERVER_ERROR),
        Json(json!({"error": {"code": code, "message": message}})),
    )
        .into_response()
}

pub async fn health() -> Json<Value> {
    Json(json!({"status": "ok"}))
}

fn parameters(request: &Request, rules: &[(&str, i64, i64)]) -> Option<BTreeMap<String, i64>> {
    let full_url = request.full_url();
    let query = full_url.split_once('?').map_or("", |(_, query)| query);
    let mut values = rules
        .iter()
        .map(|(key, value, _)| (key.to_string(), *value))
        .collect::<BTreeMap<_, _>>();
    let mut seen = std::collections::BTreeSet::new();
    for (key, value) in url::form_urlencoded::parse(query.as_bytes()) {
        let (_, _, max) = rules.iter().find(|(name, _, _)| *name == key)?;
        if !seen.insert(key.to_string()) {
            return None;
        }
        let number = positive(&value)?;
        if number > *max {
            return None;
        }
        values.insert(key.to_string(), number);
    }
    Some(values)
}

fn positive(value: &str) -> Option<i64> {
    if value.is_empty()
        || value.len() > 9
        || value.starts_with('0')
        || !value.bytes().all(|byte| byte.is_ascii_digit())
    {
        return None;
    }
    value.parse().ok()
}

pub async fn index(request: Request) -> laravel::Result<Response> {
    let Some(params) = parameters(&request, &[("page", 1, 1000000), ("per_page", 20, 100)]) else {
        return Ok(error(422));
    };
    let page = params["page"];
    let per_page = params["per_page"];
    let offset = (page - 1) * per_page;
    let total = db::query!("SELECT COUNT(*) AS total FROM posts")
        .scalar::<i64>()
        .await?
        .unwrap_or(0);
    let posts = db::query!(
        "SELECT id, title, body FROM posts ORDER BY id ASC LIMIT {per_page} OFFSET {offset}"
    )
    .select_as::<Post>()
    .await?;
    Ok(
        Json(json!({"data": posts, "meta": {"page": page, "per_page": per_page, "total": total}}))
            .into_response(),
    )
}

pub async fn show(Params(id): Params<String>) -> laravel::Result<Response> {
    let Some(id) = positive(&id) else {
        return Ok(error(404));
    };
    let post = db::query!("SELECT id, title, body FROM posts WHERE id = {id}")
        .select_one_as::<Post>()
        .await?;
    Ok(match post {
        Some(post) => Json(json!({"data": post})).into_response(),
        None => error(404),
    })
}

pub async fn store(request: Request) -> laravel::Result<Response> {
    let media_type = request
        .header("content-type")
        .unwrap_or("")
        .split(';')
        .next()
        .unwrap_or("")
        .trim();
    if !media_type.eq_ignore_ascii_case("application/json") {
        return Ok(error(415));
    }
    let Some(raw) = request.content() else {
        return Ok(error(400));
    };
    if raw.len() > 65536 {
        return Ok(error(413));
    }
    let input: Value = match serde_json::from_slice(raw.as_ref()) {
        Ok(value) => value,
        Err(_) => return Ok(error(400)),
    };
    let Some(object) = input.as_object() else {
        return Ok(error(422));
    };
    if object.keys().any(|key| key != "title" && key != "body") {
        return Ok(error(422));
    }
    let (Some(title), Some(body)) = (input["title"].as_str(), input["body"].as_str()) else {
        return Ok(error(422));
    };
    if !valid_text(title, 200) || !valid_text(body, 10000) {
        return Ok(error(422));
    }
    let post = db::query!(
        "INSERT INTO posts (title, body) VALUES ({title}, {body}) RETURNING id, title, body"
    )
    .insert_returning_as::<Post>()
    .await?
    .or_abort(500)?;
    Ok((StatusCode::CREATED, Json(json!({"data": post}))).into_response())
}

fn valid_text(value: &str, max: usize) -> bool {
    !value.is_empty() && value.len() <= max && !value.contains('\0')
}

pub async fn cpu(request: Request) -> laravel::Result<Response> {
    let Some(params) = parameters(&request, &[("limit", 50000, 100000)]) else {
        return Ok(error(422));
    };
    let limit = params["limit"] as u64;
    let permit = CPU_SLOTS.acquire().await?;
    let result = laravel::task::spawn_blocking(move || {
        let _permit = permit;
        crate::workload::primes(limit)
    })
    .await?;
    Ok(Json(result).into_response())
}
