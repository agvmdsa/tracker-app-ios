"use client";

import { useState } from "react";
import styles from "./ModelResults.module.css";
import { RESULT_SETS, type Metric, type ResultSet } from "@/lib/results";

const format = (value: number, metric: Metric) =>
  value.toLocaleString("pt-BR", {
    minimumFractionDigits: metric.unit === "%" ? 1 : 3,
    maximumFractionDigits: metric.unit === "%" ? 1 : 3,
  });

function ResultPanel({ set }: { set: ResultSet }) {
  const [metricIndex, setMetricIndex] = useState(set.defaultMetric);
  const metric = set.metrics[metricIndex];
  const rows = set.groups.flatMap((group) => group.rows);
  const values = rows.map((row) => row.values[metricIndex]);
  const max = metric.unit === "%" ? 100 : Math.ceil(Math.max(...values));
  // Erro: menor é melhor; fração até 1 ou 2 m: maior é melhor.
  const best = metric.unit === "%" ? Math.max(...values) : Math.min(...values);

  return (
    <div>
      <h3 className={styles.title}>{set.title}</h3>
      <p className={styles.description}>{set.description}</p>

      <div className={styles.metricRow} role="group" aria-label="Métrica do gráfico">
        {set.metrics.map((m, index) => (
          <button
            key={m.label}
            type="button"
            className={styles.metricButton}
            aria-pressed={index === metricIndex}
            onClick={() => setMetricIndex(index)}
          >
            {m.label}
          </button>
        ))}
      </div>

      <ul className={styles.chart} aria-label={`${metric.label} por método`}>
        {rows.map((row) => {
          const value = row.values[metricIndex];
          return (
            <li key={row.method} className={styles.chartRow}>
              <span className={styles.chartLabel}>{row.method}</span>
              <span className={styles.track} aria-hidden="true">
                <span
                  className={`${styles.bar} ${value === best ? styles.barBest : ""}`}
                  style={{ width: `${(100 * value) / max}%` }}
                />
              </span>
              <span className={styles.chartValue}>{format(value, metric)}</span>
            </li>
          );
        })}
      </ul>

      <div className={styles.tableWrap}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Método</th>
              {set.metrics.map((m) => (
                <th key={m.short} scope="col" className={styles.num}>
                  {m.short}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {set.groups.map((group, groupIndex) => [
              group.label ? (
                <tr key={`group-${groupIndex}`} className={styles.groupRow}>
                  <th colSpan={set.metrics.length + 1} scope="colgroup">
                    {group.label}
                  </th>
                </tr>
              ) : null,
              ...group.rows.map((row) => (
                <tr key={row.method}>
                  <td>{row.method}</td>
                  {row.values.map((value, index) => (
                    <td key={set.metrics[index].short} className={styles.num}>
                      {format(value, set.metrics[index])}
                    </td>
                  ))}
                </tr>
              )),
            ])}
          </tbody>
        </table>
      </div>

      {set.note ? <p className={styles.note}>{set.note}</p> : null}
      <a className={styles.link} href={set.notebook.href} target="_blank" rel="noreferrer">
        {set.notebook.label}
      </a>
    </div>
  );
}

export function ModelResults() {
  const [active, setActive] = useState(RESULT_SETS[0].id);
  const set = RESULT_SETS.find((s) => s.id === active) ?? RESULT_SETS[0];

  return (
    <section className={styles.card} aria-labelledby="model-results-title">
      <div className={styles.head}>
        <h2 id="model-results-title" className={styles.panelTitle}>
          Resultados dos modelos
        </h2>
        <div className={styles.tabs} role="group" aria-label="Conjunto de resultados">
          {RESULT_SETS.map((s) => (
            <button
              key={s.id}
              type="button"
              className={styles.tab}
              aria-pressed={s.id === active}
              onClick={() => setActive(s.id)}
            >
              {s.tab}
            </button>
          ))}
        </div>
      </div>
      <ResultPanel key={set.id} set={set} />
    </section>
  );
}
