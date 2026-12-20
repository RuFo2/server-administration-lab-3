# Лабораторная работа № 3. Счётчики eBPF в Grafana

Попова Мария Вячеславовна, ИКС-23-1б

На хосте Ubuntu `bpftrace` считает события ядра, а [экспортёр на Python](exporter.py) отдаёт их по HTTP. Prometheus собирает метрики каждые две секунды. Prometheus и Grafana запускаются в Docker Compose, дашборд и источник данных подключаются автоматически.

```mermaid
flowchart LR
    subgraph Linux["Хост Linux"]
        B["bpftrace"] --> E["Python · /metrics :9435"]
    end
    subgraph Compose["Docker Compose"]
        P["Prometheus"] --> G["Grafana"]
    end
    E -->|"Сбор каждые 2 с"| P
```

| Счётчик | Событие ядра |
|---|---|
| `ebpf_sched_forks_total` | `sched_process_fork`, создание задачи, включая потоки |
| `ebpf_sched_execs_total` | `sched_process_exec`, успешное выполнение новой программы в процессе |

`bpftrace` публикует накопленные значения из BPF-карты каждую секунду. На графике Grafana показана скорость роста счётчиков за последние 30 секунд. Ниже выводятся суммарные значения с запуска и доступность экспортёра по метрике `up`.

## Запуск на Linux

Нужны Docker Engine с Compose, Python 3 и bpftrace. Для Ubuntu 24.04:

```bash
sudo apt-get update
sudo apt-get install bpftrace python3 docker.io docker-compose-v2
sudo systemctl start docker
```

В каталоге работы запустите экспортёр на адресе Docker-моста. Оставьте его работать в первом терминале:

```bash
bridge_ip=$(sudo docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
sudo python3 exporter.py --listen "$bridge_ip"
```

Во втором терминале запустите стек:

```bash
sudo docker compose up -d
```

- [Дашборд Grafana](http://127.0.0.1:3000/d/ebpf-processes/ebpf-e28094-sobytija-processov-linux) доступен локально в режиме просмотра.
- [Цель в Prometheus](http://127.0.0.1:9090/targets) должна перейти в состояние **UP**. Prometheus обращается к экспортёру по имени `host.docker.internal` через шлюз Docker.

Если стек запущен в Linux-ВМ, откройте эти адреса на своём компьютере через SSH-туннель:

```bash
ssh -N -L 3000:127.0.0.1:3000 -L 9090:127.0.0.1:9090 user@vm
```

## Проверка

Запустите короткую серию процессов на Linux-хосте и проверьте, как выросли значения на дашборде:

```bash
for ((i = 0; i < 350; i++)); do ( : ); /bin/true; done
```

Каждая итерация создаёт два дочерних процесса, при этом только запуск `/bin/true` даёт событие exec. В контрольном прогоне Prometheus показал `up = 1`, счётчик fork вырос с 811 до 1628, а exec — с 365 до 779. Счётчики включают и фоновую активность Linux-хоста.

![Дашборд Grafana со счётчиками fork и exec](screenshots/grafana.png)

![Prometheus собирает метрики экспортёра на хосте](screenshots/prometheus.png)

Для остановки используйте `sudo docker compose down` и `Ctrl+C` в терминале экспортёра.

[Конфигурация Prometheus](https://prometheus.io/docs/prometheus/latest/configuration/configuration/) · [Конфигурация Grafana из файлов](https://grafana.com/docs/grafana/latest/administration/provisioning/)
