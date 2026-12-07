<?php
require __DIR__.'/../vendor/autoload.php';
foreach ([[1, 0, 0], [2, 1, 2], [10, 4, 17], [100, 25, 1060], [50000, 5133, 121013308]] as [$limit, $count, $checksum]) {
    $expected = ['limit' => $limit, 'count' => $count, 'checksum' => $checksum];
    if (App\Workload::primes($limit) !== $expected) {
        throw new RuntimeException("Resultado incorreto para limite $limit");
    }
}
echo "5 vetores de CPU verificados.\n";
