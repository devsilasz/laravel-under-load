#[derive(Debug, PartialEq, serde::Serialize)]
pub struct PrimeResult {
    pub limit: u64,
    pub count: u64,
    pub checksum: u64,
}

pub fn primes(limit: u64) -> PrimeResult {
    let mut result = PrimeResult {
        limit,
        count: 0,
        checksum: 0,
    };
    for candidate in 2..=limit {
        let mut prime = true;
        let mut divisor = 2;
        while divisor * divisor <= candidate {
            if candidate % divisor == 0 {
                prime = false;
                break;
            }
            divisor += 1;
        }
        if prime {
            result.count += 1;
            result.checksum += candidate;
        }
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn known_prime_vectors() {
        for (limit, count, checksum) in [
            (1, 0, 0),
            (2, 1, 2),
            (10, 4, 17),
            (100, 25, 1060),
            (50000, 5133, 121013308),
        ] {
            assert_eq!(
                primes(limit),
                PrimeResult {
                    limit,
                    count,
                    checksum
                }
            );
        }
    }
}
