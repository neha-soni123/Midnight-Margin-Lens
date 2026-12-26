# Answer table

## 1. Delivered orders
```sql
SELECT COUNT(*) orders FROM o
```
**Result**
```
 orders
 316981
```
**Interpretation:** Base volume for all analysis.

## 2. Net GMV by city since launch
```sql
SELECT city,SUM(gmv-refund) net_gmv FROM o WHERE post GROUP BY 1 ORDER BY 2 DESC
```
**Result**
```
     city     net_gmv
Bengaluru 32123771.74
   Mumbai 29164027.49
 Gurugram 17017372.66
Hyderabad 16815852.52
```
**Interpretation:** Ranks cities by retained sales.

## 3. Night order share %
```sql
SELECT 100*AVG(night::INT) pct FROM o WHERE post
```
**Result**
```
    pct
16.8904
```
**Interpretation:** Size of the night business.

## 4. AOV night vs day
```sql
SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period, AVG(gmv) aov FROM o WHERE post GROUP BY 1 ORDER BY 1
```
**Result**
```
period      aov
   day 575.3008
 night 475.0760
```
**Interpretation:** Basket value comparison.

## 5. On-time % night vs day
```sql
SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period, 100*AVG((delivered_minutes<=promised_minutes)::INT) on_time FROM o WHERE post GROUP BY 1 ORDER BY 1
```
**Result**
```
period  on_time
   day  66.5840
 night  80.3122
```
**Interpretation:** Service quality comparison.

## 6. Contribution margin per order
```sql
WITH a AS (SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period,COUNT(*) n,SUM(order_margin) m FROM o WHERE post GROUP BY 1)
SELECT period,m/n AS order_level,(m-CASE WHEN period='night' THEN (SELECT SUM(store_cost) FROM sn) ELSE 0 END)/n AS after_store_cost FROM a ORDER BY 1
```
**Result**
```
period  order_level  after_store_cost
   day      97.1743           97.1743
 night      48.7096          -21.5218
```
**Interpretation:** after_store_cost is the answer; negative means loss.

## 7. Worst night city
```sql
WITH a AS (SELECT city,COUNT(*) n,SUM(order_margin) m FROM o WHERE post AND night GROUP BY 1),
s AS (SELECT city,SUM(store_cost) c FROM sn GROUP BY 1) SELECT city,(m-c)/n margin FROM a JOIN s USING(city) ORDER BY 2
```
**Result**
```
     city   margin
Hyderabad -52.1431
 Gurugram -50.6547
   Mumbai  -9.4084
Bengaluru  -1.7692
```
**Interpretation:** First row is the priority city to fix.

## 8. Night repeat rate %
```sql
SELECT 100*AVG((n>=2)::INT) pct FROM (SELECT customer_id,COUNT(*) n FROM o WHERE post AND night GROUP BY 1)
```
**Result**
```
    pct
85.7159
```
**Interpretation:** Repeat among night buyers.

## 9. Refund rate % night vs day
```sql
SELECT CASE WHEN night THEN 'night' ELSE 'day' END AS period, 100*SUM(refund)/SUM(gmv) refund_pct FROM o WHERE post GROUP BY 1 ORDER BY 1
```
**Result**
```
period  refund_pct
   day      1.8104
 night      2.7188
```
**Interpretation:** Revenue lost to refunds.

## 10. Duplicate rows removed
```sql
SELECT (SELECT COUNT(*) FROM raw)-(SELECT COUNT(DISTINCT order_id) FROM raw) dups
```
**Result**
```
 dups
 3702
```
**Interpretation:** Would have inflated sales.

## 11. Raw UTC rows
```sql
SELECT COUNT(*) utc_rows FROM raw WHERE created_at LIKE '%Z'
```
**Result**
```
 utc_rows
   102224
```
**Interpretation:** Shifted by +5:30.

## 12. Night orders per assigned user
```sql
WITH u AS (SELECT ex.customer_id,ex.experiment_group g,COUNT(o.order_id) n FROM ex LEFT JOIN o
ON o.customer_id=ex.customer_id AND o.post AND o.night GROUP BY 1,2), a AS (SELECT g,COUNT(*) users,AVG(n) per_user FROM u GROUP BY 1)
SELECT *,100*(per_user/MAX(per_user) FILTER(WHERE g='control') OVER()-1) lift_pct FROM a ORDER BY g
```
**Result**
```
            g  users  per_user  lift_pct
      control  20902    0.6501     0.000
free_delivery  21098    0.7467    14.855
```
**Interpretation:** Intention-to-treat lift.