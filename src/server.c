#define _GNU_SOURCE
#include "server.h"
#include <poll.h>
#include <stdarg.h>

/* Global server instance for signal handling */
server_context_t g_server;

/* Predefined educational database topics (SIMATS OS Project syllabus) */
static const struct {
    const char *topic;
    const char *description;
} DEFAULT_TOPICS[] = {
    {
        "Operating system",
        "An Operating System (OS) is system software that manages computer hardware, "
        "software resources, and provides common services for computer programs. "
        "Key mechanisms demonstrated in this project include Berkeley Sockets, "
        "POSIX Threads (pthreads), and Concurrency Control via Mutexes and Semaphores."
    },
    {
        "Computer networks",
        "Computer Networks enable distributed communication across nodes via protocols. "
        "Core concepts include the OSI 7-Layer model, TCP/IP protocol suite, "
        "reliable byte-stream socket communication, port multiplexing, and flow control."
    },
    {
        "Artifical Intelligence",
        "Artificial Intelligence (AI) simulates human intelligence processes in machines. "
        "Key domains include knowledge representation, heuristic search, logic programming, "
        "deep neural networks, and automated reasoning."
    },
    {
        "Artificial Intelligence",
        "Artificial Intelligence (AI) simulates human intelligence processes in machines. "
        "Key domains include knowledge representation, heuristic search, logic programming, "
        "deep neural networks, and automated reasoning."
    },
    {
        "Machine learning",
        "Machine Learning (ML) is an application of AI providing systems the ability to "
        "automatically learn and improve from experience without being explicitly programmed. "
        "Paradigms include Supervised, Unsupervised, and Reinforcement Learning."
    },
    {
        "Cloud computing",
        "Cloud Computing delivers computing services including servers, storage, databases, "
        "networking, and software over the cloud. Core models are IaaS, PaaS, and SaaS, "
        "offering elastic scalability, high availability, and resource pooling."
    },
    {
        "Data waring",
        "Data Warehousing (Data Waring) is the process of collecting, managing, and storing "
        "data from diverse transactional sources into a central repository to provide "
        "meaningful business insights, reporting, and OLAP analytics."
    },
    {
        "Data warehousing",
        "Data Warehousing is the process of collecting, managing, and storing data from "
        "heterogeneous sources into a centralized, subject-oriented repository for "
        "analytical querying, business intelligence, and decision support systems."
    },
    {
        "Concurrency control",
        "Concurrency Control ensures that concurrent operations do not conflict or cause "
        "data inconsistencies. Techniques include Mutex locks (mutual exclusion), counting "
        "semaphores, binary semaphores, and reader-writer synchronization locks."
    },
    {
        "Database management",
        "A Database Management System (DBMS) coordinates safe data access, transaction "
        "durability, and query evaluation, enforcing ACID properties (Atomicity, "
        "Consistency, Isolation, Durability) under concurrent workloads."
    }
};

#define DEFAULT_TOPIC_COUNT (sizeof(DEFAULT_TOPICS) / sizeof(DEFAULT_TOPICS[0]))

/* Signal handler for graceful server shutdown */
static void handle_signal(int signum) {
    (void)signum;
    atomic_store(&g_server.is_running, 0);
}

/* Format current time string (HH:MM:SS) */
static void get_current_time_str(char *buf, size_t size) {
    time_t now = time(NULL);
    struct tm tm_info;
    localtime_r(&now, &tm_info);
    strftime(buf, size, "%H:%M:%S", &tm_info);
}

/* Format ISO-like timestamp string (YYYY-MM-DD HH:MM:SS) */
static void get_current_datetime_str(char *buf, size_t size) {
    time_t now = time(NULL);
    struct tm tm_info;
    localtime_r(&now, &tm_info);
    strftime(buf, size, "%Y-%m-%d %H:%M:%S", &tm_info);
}

/* ========================================================================= */
/* Telemetry and Thread-safe Logging                                         */
/* ========================================================================= */

void logger_init(server_context_t *ctx) {
    pthread_mutex_init(&ctx->log_mutex, NULL);
    ctx->log_fp = fopen(LOG_FILE_PATH, "a");
    if (!ctx->log_fp) {
        perror("Warning: Could not open server_events.log for appending");
    }
}

void logger_close(server_context_t *ctx) {
    pthread_mutex_lock(&ctx->log_mutex);
    if (ctx->log_fp) {
        fflush(ctx->log_fp);
        fclose(ctx->log_fp);
        ctx->log_fp = NULL;
    }
    pthread_mutex_unlock(&ctx->log_mutex);
    pthread_mutex_destroy(&ctx->log_mutex);
}

void log_event(server_context_t *ctx, const char *category, const char *fmt, ...) {
    char message[BUFFER_SIZE];
    va_list args;
    va_start(args, fmt);
    vsnprintf(message, sizeof(message), fmt, args);
    va_end(args);

    pthread_mutex_lock(&ctx->log_mutex);

    /* Write to stdout */
    if (category && strlen(category) > 0) {
        printf("[%s] %s\n", category, message);
    } else {
        printf("%s\n", message);
    }
    fflush(stdout);

    /* Append to server_events.log */
    if (ctx->log_fp) {
        char time_str[32];
        get_current_time_str(time_str, sizeof(time_str));
        if (category && strlen(category) > 0) {
            fprintf(ctx->log_fp, "[%s] %s\n", category, message);
        } else {
            fprintf(ctx->log_fp, "%s\n", message);
        }
        fflush(ctx->log_fp);
    }

    pthread_mutex_unlock(&ctx->log_mutex);
}

void log_system(server_context_t *ctx, const char *fmt, ...) {
    char message[BUFFER_SIZE];
    va_list args;
    va_start(args, fmt);
    vsnprintf(message, sizeof(message), fmt, args);
    va_end(args);

    log_event(ctx, "SYSTEM", "%s", message);
}

void log_request(server_context_t *ctx, const char *topic, const char *client_ip, int client_port) {
    pthread_mutex_lock(&ctx->log_mutex);

    /* Exact presentation format matching Slide 18 Client Activity */
    printf("Client Request -> %s\n", topic);
    printf("[REQUEST] %s\n", topic);
    fflush(stdout);

    if (ctx->log_fp) {
        fprintf(ctx->log_fp, "Client Request -> %s\n", topic);
        fprintf(ctx->log_fp, "[REQUEST] %s\n", topic);
        fflush(ctx->log_fp);
    }

    pthread_mutex_unlock(&ctx->log_mutex);

    (void)client_ip;
    (void)client_port;
}

void log_thread(server_context_t *ctx, unsigned long thread_id, const char *action) {
    pthread_mutex_lock(&ctx->log_mutex);

    /* Exact presentation format matching Slide 18/19 Thread Monitor */
    if (strcmp(action, "active") == 0) {
        printf("[THREAD] %lu active\n", thread_id);
        if (ctx->log_fp) {
            fprintf(ctx->log_fp, "[THREAD] %lu active\n", thread_id);
            fflush(ctx->log_fp);
        }
    } else {
        printf("Thread %lu -> %s\n", thread_id, action);
        printf("[THREAD] %lu %s\n", thread_id, action);
        if (ctx->log_fp) {
            fprintf(ctx->log_fp, "Thread %lu -> %s\n", thread_id, action);
            fprintf(ctx->log_fp, "[THREAD] %lu %s\n", thread_id, action);
            fflush(ctx->log_fp);
        }
    }
    fflush(stdout);

    pthread_mutex_unlock(&ctx->log_mutex);
}

void log_stats(server_context_t *ctx) {
    pthread_mutex_lock(&ctx->metrics.mutex);
    int clients = ctx->metrics.active_clients;
    int threads = ctx->metrics.active_threads;
    unsigned long requests = ctx->metrics.total_requests;
    pthread_mutex_unlock(&ctx->metrics.mutex);

    pthread_mutex_lock(&ctx->log_mutex);
    if (ctx->log_fp) {
        fprintf(ctx->log_fp, "[STATS] clients=%d threads=%d requests=%lu\n",
                clients, threads, requests);
        fflush(ctx->log_fp);
    }
    pthread_mutex_unlock(&ctx->log_mutex);
}

/* ========================================================================= */
/* Request Queue Operations (Counting Semaphores + Mutex)                    */
/* ========================================================================= */

int queue_init(request_queue_t *q) {
    q->head = 0;
    q->tail = 0;
    q->count = 0;
    if (pthread_mutex_init(&q->mutex, NULL) != 0) {
        return -1;
    }
    if (sem_init(&q->sem_items, 0, 0) != 0) {
        pthread_mutex_destroy(&q->mutex);
        return -1;
    }
    if (sem_init(&q->sem_slots, 0, MAX_QUEUE_SIZE) != 0) {
        sem_destroy(&q->sem_items);
        pthread_mutex_destroy(&q->mutex);
        return -1;
    }
    return 0;
}

void queue_destroy(request_queue_t *q) {
    sem_destroy(&q->sem_items);
    sem_destroy(&q->sem_slots);
    pthread_mutex_destroy(&q->mutex);
}

int queue_push(request_queue_t *q, task_t task) {
    /* Wait for an available slot in the bounded buffer */
    sem_wait(&q->sem_slots);

    /* Acquire mutex to protect queue buffer pointers */
    pthread_mutex_lock(&q->mutex);
    q->items[q->tail] = task;
    q->tail = (q->tail + 1) % MAX_QUEUE_SIZE;
    q->count++;
    pthread_mutex_unlock(&q->mutex);

    /* Signal that a new item is available for worker threads */
    sem_post(&q->sem_items);
    return 0;
}

int queue_pop(request_queue_t *q, task_t *task, atomic_int *running) {
    while (atomic_load(running)) {
        /* Timed wait on sem_items so worker threads can cleanly react to shutdown */
        struct timespec ts;
        clock_gettime(CLOCK_REALTIME, &ts);
        ts.tv_sec += 1; /* 1 second timeout check */

        if (sem_timedwait(&q->sem_items, &ts) == 0) {
            /* Item available */
            pthread_mutex_lock(&q->mutex);
            if (q->count == 0) {
                pthread_mutex_unlock(&q->mutex);
                if (!atomic_load(running)) return -1;
                continue;
            }
            *task = q->items[q->head];
            q->head = (q->head + 1) % MAX_QUEUE_SIZE;
            q->count--;
            pthread_mutex_unlock(&q->mutex);

            /* Release a slot for producer */
            sem_post(&q->sem_slots);
            return 0;
        } else {
            if (errno == ETIMEDOUT) {
                if (!atomic_load(running)) {
                    return -1;
                }
                continue;
            } else if (errno == EINTR) {
                continue;
            } else {
                break;
            }
        }
    }
    return -1;
}

/* ========================================================================= */
/* Shared Cache & Database Operations (Protected by Mutex)                   */
/* ========================================================================= */

int cache_init(shared_cache_t *cache) {
    if (pthread_mutex_init(&cache->mutex, NULL) != 0) {
        return -1;
    }
    cache->entries = malloc(sizeof(cache_entry_t) * (DEFAULT_TOPIC_COUNT + 32));
    if (!cache->entries) {
        pthread_mutex_destroy(&cache->mutex);
        return -1;
    }
    cache->entry_count = 0;
    cache->cache_hits = 0;
    cache->cache_misses = 0;

    /* Pre-populate cache with presentation educational topics */
    for (size_t i = 0; i < DEFAULT_TOPIC_COUNT; i++) {
        strncpy(cache->entries[i].topic, DEFAULT_TOPICS[i].topic, MAX_TOPIC_LEN - 1);
        cache->entries[i].topic[MAX_TOPIC_LEN - 1] = '\0';
        strncpy(cache->entries[i].description, DEFAULT_TOPICS[i].description, MAX_RESPONSE_LEN - 1);
        cache->entries[i].description[MAX_RESPONSE_LEN - 1] = '\0';
        cache->entries[i].access_count = 0;
        cache->entries[i].last_accessed = time(NULL);
        cache->entry_count++;
    }
    return 0;
}

void cache_destroy(shared_cache_t *cache) {
    pthread_mutex_lock(&cache->mutex);
    if (cache->entries) {
        free(cache->entries);
        cache->entries = NULL;
    }
    pthread_mutex_unlock(&cache->mutex);
    pthread_mutex_destroy(&cache->mutex);
}

const char *cache_lookup(shared_cache_t *cache, const char *topic, bool *hit) {
    pthread_mutex_lock(&cache->mutex);

    for (int i = 0; i < cache->entry_count; i++) {
        if (strcasecmp(cache->entries[i].topic, topic) == 0) {
            cache->entries[i].access_count++;
            cache->entries[i].last_accessed = time(NULL);
            cache->cache_hits++;
            if (hit) *hit = true;
            const char *desc = cache->entries[i].description;
            pthread_mutex_unlock(&cache->mutex);
            return desc;
        }
    }

    cache->cache_misses++;
    if (hit) *hit = false;
    pthread_mutex_unlock(&cache->mutex);
    return NULL;
}

/* ========================================================================= */
/* Client Registry Operations (Protected by Mutex)                           */
/* ========================================================================= */

void registry_init(client_registry_t *reg) {
    pthread_mutex_init(&reg->mutex, NULL);
    reg->active_count = 0;
    memset(reg->clients, 0, sizeof(reg->clients));
}

void registry_destroy(client_registry_t *reg) {
    pthread_mutex_destroy(&reg->mutex);
}

void registry_add(client_registry_t *reg, int fd, const char *ip, int port) {
    pthread_mutex_lock(&reg->mutex);
    for (int i = 0; i < MAX_QUEUE_SIZE; i++) {
        if (!reg->clients[i].active) {
            reg->clients[i].fd = fd;
            strncpy(reg->clients[i].ip, ip, INET_ADDRSTRLEN - 1);
            reg->clients[i].port = port;
            reg->clients[i].connected_at = time(NULL);
            reg->clients[i].active = true;
            reg->active_count++;
            break;
        }
    }
    pthread_mutex_unlock(&reg->mutex);
}

void registry_remove(client_registry_t *reg, int fd) {
    pthread_mutex_lock(&reg->mutex);
    for (int i = 0; i < MAX_QUEUE_SIZE; i++) {
        if (reg->clients[i].active && reg->clients[i].fd == fd) {
            reg->clients[i].active = false;
            reg->active_count--;
            break;
        }
    }
    pthread_mutex_unlock(&reg->mutex);
}

/* ========================================================================= */
/* HTTP and Text Request Handling                                            */
/* ========================================================================= */

/* Decode URL encoded strings (e.g., %20 -> space) */
static void url_decode(char *dst, const char *src, size_t dst_len) {
    size_t d = 0;
    while (*src && d + 1 < dst_len) {
        if (*src == '%' && isxdigit((unsigned char)*(src + 1)) && isxdigit((unsigned char)*(src + 2))) {
            char hex[3] = { *(src + 1), *(src + 2), '\0' };
            dst[d++] = (char)strtol(hex, NULL, 16);
            src += 3;
        } else if (*src == '+') {
            dst[d++] = ' ';
            src++;
        } else {
            dst[d++] = *src++;
        }
    }
    dst[d] = '\0';
}

/* Trim leading and trailing whitespace */
static void trim_whitespace(char *str) {
    char *end;
    while (isspace((unsigned char)*str)) str++;
    if (*str == 0) return;
    end = str + strlen(str) - 1;
    while (end > str && isspace((unsigned char)*end)) end--;
    end[1] = '\0';
}

void parse_and_respond(server_context_t *ctx, task_t *task, const char *raw_req, char *resp_buf, size_t resp_size) {
    bool is_http = false;
    char topic[MAX_TOPIC_LEN] = {0};

    /* Check if request begins with HTTP verb */
    if (strncmp(raw_req, "GET ", 4) == 0 || strncmp(raw_req, "POST ", 5) == 0 || strncmp(raw_req, "HEAD ", 5) == 0) {
        is_http = true;
        const char *path_start = strchr(raw_req, ' ');
        if (path_start) {
            path_start++;
            const char *path_end = strchr(path_start, ' ');
            if (path_end) {
                char raw_path[MAX_TOPIC_LEN] = {0};
                size_t len = path_end - path_start;
                if (len >= sizeof(raw_path)) len = sizeof(raw_path) - 1;
                strncpy(raw_path, path_start, len);
                raw_path[len] = '\0';

                /* Decode URL path */
                url_decode(topic, raw_path, sizeof(topic));
            }
        }

        /* Clean leading slash */
        if (topic[0] == '/') {
            memmove(topic, topic + 1, strlen(topic));
        }
    } else {
        /* Plain text request: extract first line */
        strncpy(topic, raw_req, sizeof(topic) - 1);
        topic[sizeof(topic) - 1] = '\0';
        char *nl = strpbrk(topic, "\r\n");
        if (nl) *nl = '\0';
    }

    trim_whitespace(topic);

    /* If request was an HTTP root or empty path, serve default info */
    if (is_http && (strlen(topic) == 0 || strcmp(topic, "index.html") == 0)) {
        strncpy(topic, "Operating system", sizeof(topic) - 1);
    }

    /* Log request telemetry */
    log_request(ctx, topic, task->client_ip, task->client_port);

    /* Update metrics counter with mutex */
    pthread_mutex_lock(&ctx->metrics.mutex);
    ctx->metrics.total_requests++;
    unsigned long current_request_num = ctx->metrics.total_requests;
    pthread_mutex_unlock(&ctx->metrics.mutex);

    /* Lookup topic in shared educational cache */
    bool is_cache_hit = false;
    const char *desc = cache_lookup(&ctx->cache, topic, &is_cache_hit);

    char content_body[MAX_RESPONSE_LEN];
    if (desc) {
        snprintf(content_body, sizeof(content_body),
                 "[SIMATS SERVER 200 OK] Topic: %s (Worker Thread %lu)\n"
                 "====================================================\n"
                 "Topic: %s\n"
                 "Cache Status: [%s]\n"
                 "Worker Thread ID: %lu\n"
                 "Request Number: #%lu\n"
                 "Client Address: %s:%d\n"
                 "----------------------------------------------------\n"
                 "Summary:\n%s\n"
                 "====================================================\n",
                 topic,
                 (unsigned long)pthread_self(),
                 topic,
                 is_cache_hit ? "CACHE HIT" : "CACHE MISS",
                 (unsigned long)pthread_self(),
                 current_request_num,
                 task->client_ip,
                 task->client_port,
                 desc);
    } else {
        snprintf(content_body, sizeof(content_body),
                 "[SIMATS SERVER 200 OK] Topic: %s (Worker Thread %lu)\n"
                 "====================================================\n"
                 "Topic: %s (Standard Query)\n"
                 "Status: Processed successfully by Multithreaded Pool\n"
                 "Worker Thread ID: %lu\n"
                 "Request Number: #%lu\n"
                 "Client Address: %s:%d\n"
                 "----------------------------------------------------\n"
                 "Response:\n"
                 "Your request for '%s' was handled safely using\n"
                 "POSIX threads and mutex-protected concurrency control.\n"
                 "====================================================\n",
                 topic,
                 (unsigned long)pthread_self(),
                 topic,
                 (unsigned long)pthread_self(),
                 current_request_num,
                 task->client_ip,
                 task->client_port,
                 topic);
    }

    /* Format response buffer based on protocol */
    if (is_http) {
        snprintf(resp_buf, resp_size,
                 "HTTP/1.1 200 OK\r\n"
                 "Server: SIMATS-Multithreaded-Web-Server/1.0\r\n"
                 "Content-Type: text/plain; charset=UTF-8\r\n"
                 "Content-Length: %zu\r\n"
                 "Connection: close\r\n"
                 "\r\n"
                 "%s",
                 strlen(content_body),
                 content_body);
    } else {
        snprintf(resp_buf, resp_size, "%s", content_body);
    }
}

/* ========================================================================= */
/* Worker Thread Function and Connection Handling                            */
/* ========================================================================= */

void handle_client_connection(server_context_t *ctx, task_t *task, int worker_index) {
    char req_buf[BUFFER_SIZE] = {0};
    char resp_buf[MAX_RESPONSE_LEN * 2] = {0};
    int client_fd = task->client_fd;

    /* Update worker state */
    ctx->workers[worker_index].state = THREAD_STATE_ACTIVE;

    /* Update metrics: active_threads */
    pthread_mutex_lock(&ctx->metrics.mutex);
    ctx->metrics.active_threads++;
    pthread_mutex_unlock(&ctx->metrics.mutex);

    log_stats(ctx);

    /* Read request from client socket */
    ssize_t bytes_read = recv(client_fd, req_buf, sizeof(req_buf) - 1, 0);
    if (bytes_read > 0) {
        req_buf[bytes_read] = '\0';
        parse_and_respond(ctx, task, req_buf, resp_buf, sizeof(resp_buf));

        /* Brief processing simulation (30ms) to demonstrate concurrency across thread pool */
        usleep(30000);

        /* Send response */
        send(client_fd, resp_buf, strlen(resp_buf), 0);

        /* Log thread processing completion matching Slide 18 */
        log_thread(ctx, (unsigned long)pthread_self(), "Processed Request");

        /* Append JSON telemetry line for dashboard */
        char dt_str[32];
        get_current_datetime_str(dt_str, sizeof(dt_str));

        pthread_mutex_lock(&ctx->metrics.mutex);
        unsigned long current_total_reqs = ctx->metrics.total_requests;
        pthread_mutex_unlock(&ctx->metrics.mutex);

        pthread_mutex_lock(&ctx->log_mutex);
        if (ctx->log_fp) {
            fprintf(ctx->log_fp,
                    "{\"timestamp\":\"%s\",\"event\":\"request_processed\",\"thread_id\":%lu,\"client\":\"%s:%d\",\"total_requests\":%lu}\n",
                    dt_str,
                    (unsigned long)pthread_self(),
                    task->client_ip,
                    task->client_port,
                    current_total_reqs);
            fflush(ctx->log_fp);
        }
        pthread_mutex_unlock(&ctx->log_mutex);
    }

    /* Close client connection */
    close(client_fd);
    task->client_fd = -1;

    /* Remove from client tracking registry */
    registry_remove(&ctx->registry, client_fd);

    /* Update metrics: active_clients and active_threads */
    pthread_mutex_lock(&ctx->metrics.mutex);
    if (ctx->metrics.active_clients > 0) ctx->metrics.active_clients--;
    if (ctx->metrics.active_threads > 0) ctx->metrics.active_threads--;
    int remaining_clients = ctx->metrics.active_clients;
    pthread_mutex_unlock(&ctx->metrics.mutex);

    log_event(ctx, "CLIENT_DISCONNECTED", "%s:%d active=%d",
              task->client_ip, task->client_port, remaining_clients);

    ctx->workers[worker_index].state = THREAD_STATE_IDLE;
    log_stats(ctx);
}

void *worker_thread_func(void *arg) {
    worker_thread_t *worker = (worker_thread_t *)arg;
    server_context_t *ctx = &g_server;

    worker->thread_id = (unsigned long)pthread_self();
    worker->state = THREAD_STATE_IDLE;

    /* Announce thread active state matching Slide 19 */
    log_thread(ctx, worker->thread_id, "active");

    while (atomic_load(&ctx->is_running)) {
        task_t task;
        worker->state = THREAD_STATE_WAITING;

        /* Retrieve task from thread-safe queue */
        if (queue_pop(&ctx->queue, &task, &ctx->is_running) == 0) {
            handle_client_connection(ctx, &task, worker->worker_index);
        }
    }

    worker->state = THREAD_STATE_TERMINATED;
    return NULL;
}

/* ========================================================================= */
/* Server Lifecycle Management                                               */
/* ========================================================================= */

int server_init(server_context_t *ctx, int port, int pool_size) {
    memset(ctx, 0, sizeof(server_context_t));
    ctx->port = port > 0 ? port : DEFAULT_PORT;
    ctx->pool_size = (pool_size > 0 && pool_size <= MAX_THREADS) ? pool_size : DEFAULT_THREAD_POOL_SIZE;
    ctx->listen_fd = -1;
    atomic_store(&ctx->is_running, 0);

    /* Initialize Logger */
    logger_init(ctx);

    /* Initialize Metrics */
    pthread_mutex_init(&ctx->metrics.mutex, NULL);
    ctx->metrics.total_requests = 0;
    ctx->metrics.active_clients = 0;
    ctx->metrics.active_threads = 0;
    ctx->metrics.start_time = time(NULL);

    /* Initialize Request Queue */
    if (queue_init(&ctx->queue) != 0) {
        log_system(ctx, "Failed to initialize request queue");
        return -1;
    }

    /* Initialize Shared Database & Cache */
    if (cache_init(&ctx->cache) != 0) {
        log_system(ctx, "Failed to initialize shared cache");
        queue_destroy(&ctx->queue);
        return -1;
    }

    /* Initialize Client Registry */
    registry_init(&ctx->registry);

    return 0;
}

int server_start(server_context_t *ctx) {
    struct sockaddr_in serv_addr;

    /* 1. Create Berkeley TCP/IP Socket */
    log_system(ctx, "Starting Server...");
    ctx->listen_fd = socket(AF_INET, SOCK_STREAM, 0);
    if (ctx->listen_fd < 0) {
        log_system(ctx, "Socket creation failed: %s", strerror(errno));
        return -1;
    }

    /* Allow rapid address reuse */
    int opt = 1;
    if (setsockopt(ctx->listen_fd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt)) < 0) {
        log_system(ctx, "Warning: setsockopt SO_REUSEADDR failed: %s", strerror(errno));
    }

    /* Set socket non-blocking for clean poll-based accept loop */
    int flags = fcntl(ctx->listen_fd, F_GETFL, 0);
    if (flags != -1) {
        fcntl(ctx->listen_fd, F_SETFL, flags | O_NONBLOCK);
    }

    /* 2. Bind Socket to Port */
    memset(&serv_addr, 0, sizeof(serv_addr));
    serv_addr.sin_family = AF_INET;
    serv_addr.sin_addr.s_addr = htonl(INADDR_ANY);
    serv_addr.sin_port = htons(ctx->port);

    if (bind(ctx->listen_fd, (struct sockaddr *)&serv_addr, sizeof(serv_addr)) < 0) {
        log_system(ctx, "Socket bind failed on port %d: %s", ctx->port, strerror(errno));
        close(ctx->listen_fd);
        ctx->listen_fd = -1;
        return -1;
    }

    /* 3. Listen for Incoming Connections */
    if (listen(ctx->listen_fd, 64) < 0) {
        log_system(ctx, "Socket listen failed: %s", strerror(errno));
        close(ctx->listen_fd);
        ctx->listen_fd = -1;
        return -1;
    }

    atomic_store(&ctx->is_running, 1);

    /* Matching exact Slide 18 Server Logs line: */
    log_system(ctx, "Server Started Successfully");
    log_system(ctx, "Server Started Successfully on port %d", ctx->port);

    /* 4. Spawn POSIX Worker Threads (Thread Pool) */
    for (int i = 0; i < ctx->pool_size; i++) {
        ctx->workers[i].worker_index = i;
        ctx->workers[i].state = THREAD_STATE_IDLE;
        if (pthread_create(&ctx->workers[i].thread_handle, NULL, worker_thread_func, &ctx->workers[i]) != 0) {
            log_system(ctx, "Failed to create worker thread %d: %s", i + 1, strerror(errno));
            ctx->pool_size = i;
            break;
        }
    }
    log_system(ctx, "Initialized %d worker threads in pool", ctx->pool_size);

    /* 5. Non-blocking Accept Loop with poll() */
    struct pollfd pfd;
    pfd.fd = ctx->listen_fd;
    pfd.events = POLLIN;

    while (atomic_load(&ctx->is_running)) {
        int ret = poll(&pfd, 1, 250); /* 250ms polling timeout */
        if (ret < 0) {
            if (errno == EINTR) continue;
            log_system(ctx, "Poll error: %s", strerror(errno));
            break;
        } else if (ret == 0) {
            /* Timeout: loop back and check is_running */
            continue;
        }

        if (pfd.revents & POLLIN) {
            struct sockaddr_in client_addr;
            socklen_t client_len = sizeof(client_addr);
            int client_fd = accept(ctx->listen_fd, (struct sockaddr *)&client_addr, &client_len);

            if (client_fd < 0) {
                if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) {
                    continue;
                }
                log_system(ctx, "Accept error: %s", strerror(errno));
                break;
            }

            /* Record client arrival */
            task_t new_task;
            new_task.client_fd = client_fd;
            new_task.client_addr = client_addr;
            new_task.client_port = ntohs(client_addr.sin_port);
            inet_ntop(AF_INET, &client_addr.sin_addr, new_task.client_ip, sizeof(new_task.client_ip));
            new_task.arrival_time = time(NULL);

            /* Track connected client */
            registry_add(&ctx->registry, client_fd, new_task.client_ip, new_task.client_port);

            pthread_mutex_lock(&ctx->metrics.mutex);
            ctx->metrics.active_clients++;
            int current_active = ctx->metrics.active_clients;
            pthread_mutex_unlock(&ctx->metrics.mutex);

            log_event(ctx, "CLIENT_CONNECTED", "%s:%d active=%d",
                      new_task.client_ip, new_task.client_port, current_active);

            /* Dispatch task to thread-safe worker queue */
            queue_push(&ctx->queue, new_task);
        }
    }

    server_stop(ctx);
    return 0;
}

void server_stop(server_context_t *ctx) {
    if (!atomic_load(&ctx->is_running) && ctx->listen_fd < 0) {
        return;
    }

    atomic_store(&ctx->is_running, 0);

    /* Close listen socket to unblock any network calls */
    if (ctx->listen_fd >= 0) {
        shutdown(ctx->listen_fd, SHUT_RDWR);
        close(ctx->listen_fd);
        ctx->listen_fd = -1;
    }

    /* Unblock all worker threads waiting on queue */
    for (int i = 0; i < ctx->pool_size; i++) {
        sem_post(&ctx->queue.sem_items);
    }

    /* Join all worker threads */
    for (int i = 0; i < ctx->pool_size; i++) {
        if (ctx->workers[i].thread_handle) {
            pthread_join(ctx->workers[i].thread_handle, NULL);
            ctx->workers[i].thread_handle = 0;
        }
    }

    /* Exact presentation format matching Slide 19 */
    log_system(ctx, "Server Stopped");
}

void server_destroy(server_context_t *ctx) {
    server_stop(ctx);
    queue_destroy(&ctx->queue);
    cache_destroy(&ctx->cache);
    registry_destroy(&ctx->registry);
    pthread_mutex_destroy(&ctx->metrics.mutex);
    logger_close(ctx);
}

/* ========================================================================= */
/* Main Entry Point                                                          */
/* ========================================================================= */

int main(int argc, char *argv[]) {
    int port = DEFAULT_PORT;
    int threads = DEFAULT_THREAD_POOL_SIZE;

    /* Parse command line arguments */
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "-p") == 0 || strcmp(argv[i], "--port") == 0) {
            if (i + 1 < argc) {
                port = atoi(argv[++i]);
            }
        } else if (strcmp(argv[i], "-t") == 0 || strcmp(argv[i], "--threads") == 0) {
            if (i + 1 < argc) {
                threads = atoi(argv[++i]);
            }
        } else if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {
            printf("Usage: %s [options]\n", argv[0]);
            printf("Options:\n");
            printf("  -p, --port <port>       Port to listen on (default: %d)\n", DEFAULT_PORT);
            printf("  -t, --threads <num>     Thread pool worker count (default: %d)\n", DEFAULT_THREAD_POOL_SIZE);
            printf("  -h, --help              Show this help message\n");
            return 0;
        }
    }

    /* Setup Signal Handlers for Clean Graceful Termination */
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = handle_signal;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGTERM, &sa, NULL);

    /* Ignore SIGPIPE so broken client connections do not crash the server */
    signal(SIGPIPE, SIG_IGN);

    /* Initialize Server */
    if (server_init(&g_server, port, threads) != 0) {
        fprintf(stderr, "Fatal error: Server initialization failed.\n");
        return 1;
    }

    /* Start Accept Loop and Thread Pool Execution */
    server_start(&g_server);

    /* Clean Up Resources */
    server_destroy(&g_server);

    return 0;
}
