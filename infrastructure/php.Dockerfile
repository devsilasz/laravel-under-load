FROM php:8.5.2-fpm-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends nginx libpq-dev libonig-dev libxml2-dev unzip curl \
    && docker-php-ext-install pdo_pgsql mbstring \
    && php -r 'if (!extension_loaded("dom")) { fwrite(STDERR, "The PHP base image must provide ext-dom.\n"); exit(1); }' \
    && rm -rf /var/lib/apt/lists/*
COPY --from=composer:2.9.3 /usr/bin/composer /usr/local/bin/composer
WORKDIR /app
COPY laravel-php/ /app/
RUN mkdir -p bootstrap/cache storage/framework/cache storage/framework/sessions storage/framework/views storage/logs \
    && composer install --no-dev --prefer-dist --no-interaction --classmap-authoritative \
    && chown -R www-data:www-data bootstrap/cache storage
COPY infrastructure/nginx.conf /etc/nginx/nginx.conf
COPY infrastructure/php.ini /usr/local/etc/php/conf.d/lab.ini
COPY infrastructure/fpm.conf /usr/local/etc/php-fpm.d/zz-lab.conf
COPY infrastructure/php-entrypoint.sh /usr/local/bin/lab-start
EXPOSE 8000
CMD ["sh", "/usr/local/bin/lab-start"]
