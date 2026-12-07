use laravel::testing::prelude::*;

#[laravel::test]
async fn health_does_not_require_database(app: Application) {
    app.get("/health")
        .await
        .assert_ok()
        .assert_json(json!({"status": "ok"}));
}

#[laravel::test]
async fn cpu_has_known_result(app: Application) {
    app.get("/cpu?limit=10")
        .await
        .assert_ok()
        .assert_json(json!({"limit": 10, "count": 4, "checksum": 17}));
}
