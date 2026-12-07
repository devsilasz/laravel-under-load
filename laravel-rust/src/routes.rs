use crate::http;
use laravel::prelude::*;

pub fn routes(route: &mut Router) {
    route.get("/health", http::health);
    route.get("/cpu", http::cpu);
    route.get("/posts", http::index);
    route.get("/posts/{id}", http::show);
    route
        .post("/posts", http::store)
        .middleware(laravel::http::middleware::LimitBody::bytes(65536));
}
