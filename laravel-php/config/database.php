<?php
return [
    'default' => 'pgsql',
    'connections' => [
        'pgsql' => [
            'driver' => 'pgsql',
            'host' => env('DB_HOST', 'db'),
            'port' => 5432,
            'database' => env('DB_DATABASE', 'laboratory'),
            'username' => env('DB_USERNAME', 'laboratory'),
            'password' => env('DB_PASSWORD'),
            'charset' => 'utf8',
            'prefix' => '',
            'search_path' => 'public',
            'sslmode' => 'prefer',
            'options' => [PDO::ATTR_PERSISTENT => true],
        ],
    ],
];
