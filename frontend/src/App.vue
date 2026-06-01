<template>
  <div class="container">
    <div v-if="!token" class="card">
      <h2 class="title">{{ isRegister ? '账号注册' : '账号登录' }}</h2>
      <input v-model="username" placeholder="请输入用户名" class="input" />
      <input v-model="password" type="password" placeholder="请输入密码" class="input" />
      <button @click="submitAuth" class="btn">
        {{ isRegister ? '立即注册' : '立即登录' }}
      </button>
      <p @click="isRegister = !isRegister" class="toggle">
        {{ isRegister ? '已有账号？去登录' : '没有账号？去注册' }}
      </p>
    </div>

    <!-- 已登录 -->
    <div v-else>
      <div class="card">
        <div class="user-bar">
          <h3>欢迎：{{ username }}</h3>
          <div class="btn-group">
            <button @click="showPwdPanel = true" class="btn btn-outline">修改密码</button>
            <button @click="logout" class="btn">退出登录</button>
            <button @click="deleteAccount" class="btn btn-danger">注销账号</button>
          </div>
        </div>

        <div v-if="showPwdPanel" class="pwd-panel">
          <h4>修改密码</h4>
          <input v-model="oldPwd" type="password" placeholder="旧密码" class="input" />
          <input v-model="newPwd" type="password" placeholder="新密码" class="input" />
          <div class="btn-group">
            <button @click="changePwd" class="btn">确认修改</button>
            <button @click="showPwdPanel = false" class="btn btn-outline">取消</button>
          </div>
        </div>

        <div class="add-todo">
          <input v-model="todoTitle" placeholder="输入新待办" class="input" />
          <button @click="addTodo" class="btn">添加</button>
        </div>

        <div v-for="item in todoList" :key="item.id" class="todo-item">
          <span>{{ item.title }}</span>
          <button @click="delTodo(item.id)" class="btn btn-danger btn-delete">删除</button>
        </div>
        <div v-if="todoList.length === 0" class="empty">暂无待办事项</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from './api.js'

const isRegister = ref(false)
const username = ref('')
const password = ref('')
const token = ref('')
const todoTitle = ref('')
const todoList = ref([])
const showPwdPanel = ref(false)
const oldPwd = ref('')
const newPwd = ref('')

onMounted(() => {
  getTodoList()
})

async function submitAuth() {
  try {
    if (isRegister.value) {
      await api.post('/register', null, { params: { username: username.value, password: password.value } })
      alert('注册成功')
      isRegister.value = false
    } else {
      const res = await api.post('/login', null, { params: { username: username.value, password: password.value } })
      token.value = res.data.data.token
      localStorage.setItem('token', token.value)
      getTodoList()
    }
  } catch (e) {
    alert(e.response?.data?.detail || '操作失败')
  }
}

function logout() {
  token.value = ''
  localStorage.removeItem('token')
}

async function changePwd() {
  try {
    await api.post('/change-password', null, { params: { old_password: oldPwd.value, new_password: newPwd.value } })
    alert('修改成功，请重新登录')
    logout()
  } catch (e) {
    alert(e.response?.data?.detail || '修改失败')
  }
}

async function deleteAccount() {
  if (!confirm('确定注销账号吗？')) return
  try {
    await api.delete('/delete-user', { params: { password: password.value } })
    alert('注销成功')
    logout()
  } catch (e) {
    alert(e.response?.data?.detail || '注销失败')
  }
}

async function getTodoList() {
  const res = await api.get('/todo')
  console.log(res.data)
  todoList.value = res.data.data
}

async function addTodo() {
  if (!todoTitle.value) return
  await api.post('/todo', null, { params: { title: todoTitle.value } })
  todoTitle.value = ''
  getTodoList()
}

async function delTodo(id) {
  await api.delete(`/todo/${id}`)
  getTodoList()
}
</script>

<style>
@import "./style.css";
</style>