# Computer Networks: TCP and UDP

TCP and UDP are the two main transport layer protocols. They carry data between processes on different hosts, identified by port numbers.

TCP (Transmission Control Protocol) is connection-oriented and reliable. Before data moves, the two sides set up a connection with a three-way handshake: the client sends SYN, the server replies with SYN-ACK, and the client answers with ACK. TCP numbers every byte, retransmits lost segments, delivers data in order, and provides flow control and congestion control. This reliability adds overhead and delay.

UDP (User Datagram Protocol) is connectionless and unreliable. It has an 8 byte header, no handshake, no retransmission and no ordering guarantee. Because it is so light, UDP is used where speed matters more than perfect delivery, such as DNS lookups, live video, online games and voice calls.

Flow control stops a fast sender from overwhelming a slow receiver, using the receiver's advertised window. Congestion control stops senders from overwhelming the network itself. TCP does this with slow start and congestion avoidance, and it reduces its sending rate when it detects packet loss.

Connection teardown in TCP uses a four-step exchange of FIN and ACK segments, so each direction can be closed on its own.

Rule of thumb for exams: choose TCP when correctness matters, for example web pages, email and file transfer, and choose UDP when low latency matters more than occasional loss.
