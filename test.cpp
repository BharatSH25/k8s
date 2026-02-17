// Online C++ compiler to run C++ program online
#include <iostream>
class Node{
    public:
        int data;
        Node* next;
        Node(int data){
            this->data = data;
            this->next = nullptr;
        }  
};

class LinkedList{
    public:
        Node* head;
        LinkedList();
        void Display();
        void InsertAtEnd(int data);
};

LinkedList::LinkedList(){
    this->head = nullptr;
}
void LinkedList::Display(){
    if(!this->head){
        std::cout<<"No Elemnets! " << std::endl;
        return;
    }
    Node*temp = this->head;
    while(temp){
        std::cout<<temp->data << "-->";
        temp = temp->next;
    }
    std::cout<<std::endl;
}

void LinkedList::InsertAtEnd(int data){
    if(!this->head){
        this->head = new Node(data);
        return;
    }
    Node*temp = this->head;
    while(temp->next){
        temp = temp->next;
    }
    temp->next = new Node(data);
}

int main() {
    LinkedList * l = new LinkedList();
    l->InsertAtEnd(10);
    l->InsertAtEnd(20);
    l->InsertAtEnd(30);
    l->InsertAtEnd(40);
    l->Display();
    return 0;
}