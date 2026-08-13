-- India Agricultural Risk Analytics | PostgreSQL 14+
-- Tables: crop_production(state,district,crop,year,area_sown,production,yield),
-- rainfall(state,district,year,actual_rainfall,normal_rainfall), msp(crop,year,msp_value)
-- NOTE: crop_production reflects MSP-aligned crop scope only (unit-consistent production data).
-- Full unfiltered source is retained separately in data/raw/.

-- Q1. Which state-crop combinations had the highest average yield in the most recent five years?
SELECT state, crop, ROUND(AVG(yield)::numeric, 2) AS avg_yield
FROM crop_production WHERE year >= (SELECT MAX(year) - 5 FROM crop_production)
GROUP BY state, crop ORDER BY avg_yield DESC LIMIT 10;

-- Q2. How did yield change year over year? (Window function)
SELECT state, crop, year, yield, LAG(yield) OVER w AS prev_yield,
 ROUND(100.0 * (yield - LAG(yield) OVER w) / NULLIF(LAG(yield) OVER w,0),2) AS yoy_growth_pct
FROM crop_production WINDOW w AS (PARTITION BY state,crop ORDER BY year) ORDER BY state,crop,year;

-- Q3. Which state-crop combinations have the most volatile yields? (CTE + rank)
WITH volatility AS (SELECT state,crop,STDDEV_SAMP(yield) AS yield_stddev,AVG(yield) AS avg_yield FROM crop_production GROUP BY 1,2)
SELECT *, RANK() OVER (ORDER BY yield_stddev DESC) AS volatility_rank FROM volatility ORDER BY volatility_rank LIMIT 15;

-- Q4. Is current rainfall unusual against its prior three-year experience?
SELECT state,district,year,actual_rainfall, ROUND(AVG(actual_rainfall) OVER (PARTITION BY state,district ORDER BY year ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING)::numeric,2) AS prior_3yr_avg
FROM rainfall ORDER BY state,district,year;

-- Q5. Which district-years have a severe, moderate or excess rainfall deviation?
SELECT state,district,year,actual_rainfall,normal_rainfall,
 ROUND(100.0*(actual_rainfall-normal_rainfall)/NULLIF(normal_rainfall,0),2) AS rainfall_dev_pct,
 CASE WHEN actual_rainfall < .75*normal_rainfall THEN 'Severe Deficit' WHEN actual_rainfall < .90*normal_rainfall THEN 'Moderate Deficit' WHEN actual_rainfall > 1.20*normal_rainfall THEN 'Excess' ELSE 'Normal' END AS rainfall_category
FROM rainfall;

-- Q6. What is the district-year yield and rainfall-deviation relationship? (Core join)
SELECT c.state,c.district,c.crop,c.year,c.yield,r.actual_rainfall,r.normal_rainfall,
 ROUND(100.0*(r.actual_rainfall-r.normal_rainfall)/NULLIF(r.normal_rainfall,0),2) AS rainfall_dev_pct
FROM crop_production c JOIN rainfall r USING(state,district,year);

-- Q7. Where is yield volatile despite stable rainfall (a non-weather investigation list)?
WITH y AS (SELECT state,district,STDDEV_SAMP(yield) y_sd FROM crop_production GROUP BY 1,2), r AS (SELECT state,district,STDDEV_SAMP(actual_rainfall) r_sd FROM rainfall GROUP BY 1,2)
SELECT y.*,r.r_sd FROM y JOIN r USING(state,district) WHERE y.y_sd>(SELECT AVG(y_sd) FROM y) AND r.r_sd<(SELECT AVG(r_sd) FROM r) ORDER BY y.y_sd DESC;

-- Q8. How fast is MSP increasing by crop?
SELECT crop,year,msp_value,LAG(msp_value) OVER w AS prior_msp,ROUND(100.0*(msp_value-LAG(msp_value) OVER w)/NULLIF(LAG(msp_value) OVER w,0),2) msp_growth_pct FROM msp WINDOW w AS (PARTITION BY crop ORDER BY year) ORDER BY crop,year;

-- Q9. Which state-crop combinations combine volatile yield with weak MSP growth?
WITH v AS (SELECT state,crop,STDDEV_SAMP(yield) yield_sd FROM crop_production GROUP BY 1,2),
 msp_yoy AS (SELECT crop,year,100.0*(msp_value-LAG(msp_value) OVER (PARTITION BY crop ORDER BY year))/NULLIF(LAG(msp_value) OVER (PARTITION BY crop ORDER BY year),0) AS growth_pct FROM msp),
 g AS (SELECT crop,AVG(growth_pct) avg_msp_growth FROM msp_yoy GROUP BY crop)
SELECT v.*,g.avg_msp_growth,RANK() OVER(ORDER BY v.yield_sd DESC, g.avg_msp_growth NULLS LAST) risk_rank FROM v LEFT JOIN g USING(crop) ORDER BY risk_rank LIMIT 10;

-- Q10. Which crops account for the largest national production share?
SELECT crop,SUM(production) total_production,ROUND(100.0*SUM(production)/SUM(SUM(production)) OVER(),2) production_share_pct FROM crop_production GROUP BY crop ORDER BY total_production DESC LIMIT 5;

-- Q11. Which districts experienced the sharpest single-year yield losses?
WITH yoy AS (SELECT state,district,crop,year,yield,yield-LAG(yield) OVER(PARTITION BY state,district,crop ORDER BY year) AS yield_change FROM crop_production)
SELECT * FROM yoy WHERE yield_change IS NOT NULL ORDER BY yield_change LIMIT 10;

-- Q12. Are rainfall records complete enough to use?
SELECT state,district,COUNT(*) total_years,COUNT(actual_rainfall) non_null_years,COUNT(*)-COUNT(actual_rainfall) missing_years FROM rainfall GROUP BY 1,2 HAVING COUNT(*)>COUNT(actual_rainfall) ORDER BY missing_years DESC;
