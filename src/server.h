#ifndef SERVER_H
#define SERVER_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>
#include <semaphore.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <signal.h>
#include <time.h>
#include <errno.h>
#include <fcntl.h>
#include <ctype.h>
#include <stdbool.h>
#include <stdatomic.h>

/* Configuration Constants */
#define DEFAULT_PORT            8080
#define DEFAULT_THREAD_POOL_SIZE 8
#define MAX_THREADS             64
#define MAX_QUEUE_SIZE          128
#define BUFFER_SIZE             4096
#define MAX_TOPIC_LEN           256
#define MAX_RESPONSE_LEN        4096
#define LOG_FILE_PATH           "server_events.log"

/* Thread State Enumeration */
typedef enum {
    THREAD_STATE_IDLE = 0,
    THREAD_STATE_WAITING,
    THREAD_STATE_ACTIVE,
    THREAD_STATE_TERMINATED
} thread_state_t;

/* Task / Client Request Queue Item */
typedef struct {
    int client_fd;
    struct sockaddr_in client_addr;
    char client_ip[INET_ADDRSTRLEN];
    int client_port;
    time_t arrival_time;
} task_t;

/* Thread-safe Request Queue (Producer-Consumer with Semaphores & Mutex) */
typedef struct {
    task_t items[MAX_QUEUE_SIZE];
    int head;
    int tail;
    int count;
    pthread_mutex_t mutex;
    sem_t sem_items;    /* Counting semaphore for available tasks */
    sem_t sem_slots;    /* Counting semaphore for available buffer slots */
} request_queue_t;

/* Educational Topics Cache / Database Entry */
typedef struct {
    char topic[MAX_TOPIC_LEN];
    char description[MAX_RESPONSE_LEN];
    unsigned long access_count;
    time_t last_accessed;
} cache_entry_t;

/* Shared Database / Cache with Mutex Concurrency Control */
typedef struct {
    cache_entry_t *entries;
    int entry_count;
    unsigned long cache_hits;
    unsigned long cache_misses;
    pthread_mutex_t mutex;
} shared_cache_t;

/* Client Connection Tracking */
typedef struct {
    int fd;
    char ip[INET_ADDRSTRLEN];
    int port;
    time_t connected_at;
    bool active;
} client_record_t;

/* Shared Client Registry with Mutex Concurrency Control */
typedef struct {
    client_record_t clients[MAX_QUEUE_SIZE];
    int active_count;
    pthread_mutex_t mutex;
} client_registry_t;

/* Server Metrics and Telemetry with Mutex Concurrency Control */
typedef struct {
    unsigned long total_requests;
    int active_clients;
    int active_threads;
    time_t start_time;
    pthread_mutex_t mutex;
} server_metrics_t;

/* Worker Thread Context */
typedef struct {
    int worker_index;
    pthread_t thread_handle;
    unsigned long thread_id;
    thread_state_t state;
} worker_thread_t;

/* Overall Server Context */
typedef struct {
    int port;
    int listen_fd;
    int pool_size;
    atomic_int is_running;

    /* Concurrency control modules */
    request_queue_t queue;
    shared_cache_t cache;
    client_registry_t registry;
    server_metrics_t metrics;
    worker_thread_t workers[MAX_THREADS];

    /* Logging Synchronization */
    FILE *log_fp;
    pthread_mutex_t log_mutex;
} server_context_t;

/* Global Server Instance Pointer for Signal Handlers */
extern server_context_t g_server;

/* Function Declarations */
int server_init(server_context_t *ctx, int port, int pool_size);
int server_start(server_context_t *ctx);
void server_stop(server_context_t *ctx);
void server_destroy(server_context_t *ctx);

/* Request Queue Operations (Semaphore + Mutex) */
int queue_init(request_queue_t *q);
void queue_destroy(request_queue_t *q);
int queue_push(request_queue_t *q, task_t task);
int queue_pop(request_queue_t *q, task_t *task, atomic_int *running);

/* Shared Cache & Database Operations */
int cache_init(shared_cache_t *cache);
void cache_destroy(shared_cache_t *cache);
const char *cache_lookup(shared_cache_t *cache, const char *topic, bool *hit);

/* Client Tracking Operations */
void registry_init(client_registry_t *reg);
void registry_destroy(client_registry_t *reg);
void registry_add(client_registry_t *reg, int fd, const char *ip, int port);
void registry_remove(client_registry_t *reg, int fd);

/* Telemetry & Logging Functions */
void logger_init(server_context_t *ctx);
void logger_close(server_context_t *ctx);
void log_event(server_context_t *ctx, const char *category, const char *fmt, ...);
void log_system(server_context_t *ctx, const char *fmt, ...);
void log_request(server_context_t *ctx, const char *topic, const char *client_ip, int client_port);
void log_thread(server_context_t *ctx, unsigned long thread_id, const char *action);
void log_stats(server_context_t *ctx);

/* Request Processing */
void *worker_thread_func(void *arg);
void handle_client_connection(server_context_t *ctx, task_t *task, int worker_index);
void parse_and_respond(server_context_t *ctx, task_t *task, const char *raw_req, char *resp_buf, size_t resp_size);

#endif /* SERVER_H */
