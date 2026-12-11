# Operating Systems: CPU Scheduling

The CPU scheduler decides which process in the ready queue runs next. A good scheduler keeps the CPU busy, finishes processes quickly and treats processes fairly.

First-Come First-Served (FCFS) runs processes in the order they arrive. It is simple and non-preemptive, but a long process at the front makes short processes wait. This is called the convoy effect.

Shortest Job First (SJF) picks the process with the smallest next CPU burst. It gives the minimum average waiting time among non-preemptive algorithms. Its weakness is that the burst length must be predicted, and long processes can suffer starvation. The preemptive version is called Shortest Remaining Time First (SRTF).

Round Robin (RR) gives each process a fixed time quantum, usually 10 to 100 milliseconds, and then moves it to the back of the ready queue. It is preemptive and suits time-sharing systems. If the quantum is too large, RR behaves like FCFS. If it is too small, too much time is lost in context switches.

Priority scheduling runs the process with the highest priority first. Low priority processes can starve, and the standard fix is aging, which slowly raises the priority of a process the longer it waits.

Key terms: turnaround time is completion time minus arrival time. Waiting time is turnaround time minus burst time. Response time is the time from arrival to the first time the process gets the CPU.
