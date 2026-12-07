TRUNCATE TABLE posts RESTART IDENTITY;
INSERT INTO posts (title, body)
SELECT 'Post ' || n, 'Conteúdo inicial da publicação ' || n || '.'
FROM generate_series(1, 10000) AS n;
ANALYZE posts;
