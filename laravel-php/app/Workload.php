<?php
namespace App;

final class Workload
{
    public static function primes(int $limit): array
    {
        $count = 0;
        $checksum = 0;
        for ($candidate = 2; $candidate <= $limit; $candidate++) {
            $prime = true;
            for ($divisor = 2; $divisor * $divisor <= $candidate; $divisor++) {
                if ($candidate % $divisor === 0) {
                    $prime = false;
                    break;
                }
            }
            if ($prime) {
                $count++;
                $checksum += $candidate;
            }
        }
        return ['limit' => $limit, 'count' => $count, 'checksum' => $checksum];
    }
}
