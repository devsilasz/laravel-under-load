use laravel::Application;
use laravel::foundation::ApplicationBuilder;

pub fn configure() -> ApplicationBuilder {
    Application::configure()
        .with_routing(|routing, _| {
            routing.routes(crate::routes::routes);
        })
        .with_middleware(|middleware, _| {
            middleware.trust_hosts(["rust", "localhost", "127.0.0.1"]);
            middleware.remove::<laravel::http::middleware::TrimStrings>();
            middleware.remove::<laravel::http::middleware::ConvertEmptyStringsToNull>();
        })
        .with_errors(|errors, _| {
            errors.respond(|response, _error, _request| {
                crate::http::error(response.status().as_u16())
            });
        })
}
